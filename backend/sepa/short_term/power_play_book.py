"""📐 SEPA Short Term — section 2, Power Play, the book version (`SST-PP`; spec sepa_short_term v2.1 §1.3, §5.1).

Sources: TLSW p.253–255; TTLAC p.139–141. The live `power_play.py` differs (exactly 40 closes apart, no volume test,
high and low in any order, no maximum flag): it is NOT edited; its answer is printed beside ours, and so is the live
`vcp.detect` ("Power Play and VCP are two separate marks").

Flag start, step by step, using only bars up to the as-of session:
  1. H = the highest high of the last `flag_window_sessions` sessions (the longest flag plus one).
  2. Flag start = the first session in that window whose high is within `flag_zone_pct` of H.
  3. If that is the window's first session, search back `flag_search_back_sessions` only to count the true length;
     a flag longer than `flag_max_sessions` is `flag_too_long`, not a power play.
  4. The run low = the lowest low in the `run_max_sessions` sessions before the flag start.

  Forming = run done, flag under `flag_early_min_sessions`. Watch = run, flag length and depth pass. Ready /
  Buy-ready also need run volume, tight (≤ `tight_max_pct` deep, or the contraction read 'yes' inside the flag),
  dry-up and the §1.2 rules — the 10% stop rule included, so a flag deeper than about 10% can only be Watch. No tighter
  stop is invented to get a name through. Earnings and a rising long-term trend are not asked for: template failures
  are shown, not used to drop the name.

The pivot is the flag high; the stop is the flag low. The detector re-runs the pattern ending on each of the last
`SST-STATE.cross_lookback_sessions` sessions and the cross read picks the window (§1.2).
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from sepa.short_term import contraction as C
from sepa.short_term import cross as X
from sepa.short_term import rules as R
from sepa.short_term import screens as SC

RID = "SST-PP"
FORTY_TAG = "40 = TTLAC; TLSW says under"
EARLY_TAG = "early flag"
DEEP_TAG = "20–25% deep"


def _p(name):
    return R.param(RID, name)


def pattern_at(b: X.Bars, end: int) -> dict:
    """The power play ending on session `end`. {kind: none|forming|too_long|pattern, ...facts}."""
    n = end + 1
    win = _p("flag_window_sessions")
    zone = _p("flag_zone_pct")
    back = _p("flag_search_back_sessions")
    run_max = _p("run_max_sessions")
    out = {"kind": "none", "why": None, "end": end}
    if n < win:
        out["why"] = f"{n} bars: under {win}"
        return out
    ws = n - win
    H = float(np.nanmax(b.h[ws:n]))
    z = H * (1 - zone / 100)
    p = next(i for i in range(ws, n) if b.h[i] >= z)
    if p == ws:
        bs = max(0, n - back)
        p = next(i for i in range(bs, n) if b.h[i] >= z)
    flag_len = end - p
    a = p - run_max
    out.update(flag_start=p, flag_sessions=flag_len, H=H)
    if a < 0:
        out["why"] = f"under {run_max} sessions before the flag start"
        return out
    lo = X.argmin_first(b.l, a, p)
    gain = (b.h[p] / b.l[lo] - 1) * 100 if b.l[lo] > 0 else None
    run_n = p - lo
    out.update(low_i=lo, run_sessions=run_n, gain_pct=gain)
    if gain is None or not gain >= _p("run_min_gain_pct"):
        out["why"] = (f"run {gain:.1f}% in {run_n} sessions: under {_p('run_min_gain_pct'):g}%"
                      if gain is not None else "no run")
        return out
    if flag_len > _p("flag_max_sessions"):
        out.update(kind="too_long", why=f"flag_too_long: {flag_len} sessions, over {_p('flag_max_sessions')}")
        return out
    if flag_len < _p("flag_early_min_sessions"):
        out.update(kind="forming", why=f"flag {flag_len} of {_p('flag_early_min_sessions')}")
        return out
    fl_i = X.argmin_first(b.l, p + 1, n)
    flag_low = float(b.l[fl_i])
    pivot = float(np.nanmax(b.h[p:n]))
    depth = (1 - flag_low / pivot) * 100
    out.update(pivot=pivot, stop=flag_low, depth_pct=depth, flag_low_on=b.day(fl_i))
    if not X.le(depth, _p("depth_tag_max_pct")):
        out["why"] = f"flag {depth:.1f}% deep, over {_p('depth_tag_max_pct'):g}%"
        return out
    out["kind"] = "pattern"
    return out


def _parts(b: X.Bars, pt: dict) -> tuple:
    """(blockers, tags, facts) of a found pattern: run volume, tight, dry-up, and the printed facts."""
    p, lo, end = pt["flag_start"], pt["low_i"], pt["end"]
    n = end + 1
    pre_n = _p("run_vol_prior_sessions")
    first_n = _p("run_vol_first_sessions")
    blockers, tags = [], []
    pre = b.vol_per_full(lo - pre_n, lo) if lo - pre_n >= 0 else None
    run_v = b.vol_per_full(lo, p + 1)
    first_v = b.vol_per_full(lo, min(lo + first_n, p + 1))
    run_mult = (run_v / pre) if (run_v is not None and pre) else None
    first_mult = (first_v / pre) if (first_v is not None and pre) else None
    if run_mult is None:
        blockers.append("run volume unknown")
    elif not run_mult >= _p("run_vol_min_mult"):
        blockers.append(f"run volume {run_mult:.2f}×")
    con = C.vcp_read(b.c[p:n])
    tight = X.le(pt["depth_pct"], _p("tight_max_pct")) or con["answer"] == C.YES
    if not tight:
        blockers.append(f"flag not tight ({pt['depth_pct']:.1f}% deep, contraction {con['answer']})")
    flag_v = b.vol_per_full(p + 1, n)
    flag_mult = (flag_v / run_v) if (flag_v is not None and run_v) else None
    if flag_mult is None:
        blockers.append("flag volume unknown")
    elif not flag_mult < _p("flag_vol_max_mult"):
        blockers.append(f"flag volume not lighter ({flag_mult:.2f}×)")
    if pt["run_sessions"] == _p("run_max_sessions"):
        tags.append(FORTY_TAG)
    if pt["flag_sessions"] < _p("flag_min_sessions"):
        tags.append(EARLY_TAG)
    if pt["depth_pct"] > _p("depth_max_pct"):
        tags.append(DEEP_TAG)
    seg = b.c[lo:p + 1]
    one = max(((seg[i] / seg[i - 1] - 1) * 100 for i in range(1, len(seg)) if seg[i - 1] > 0), default=None)
    share = None
    if one is not None and pt["gain_pct"] and one > 0:
        share = math.log1p(one / 100) / math.log1p(pt["gain_pct"] / 100) * 100
        tags.append(f"+{one:.1f}% in one session")
    c_lo = float(np.nanmin(b.c[max(0, p - _p('run_max_sessions')):p + 1]))
    close_gain = (float(np.nanmax(b.c[lo:p + 1])) / c_lo - 1) * 100 if c_lo > 0 else None
    facts = {"low": {"date": b.day(lo), "price": X.num(b.l[lo])},
             "high": {"date": b.day(p), "price": X.num(b.h[p])},
             "run_sessions": pt["run_sessions"], "gain_pct": pt["gain_pct"], "close_gain_pct": close_gain,
             "run_vol_mult": run_mult, "run_vol_first_mult": first_mult,
             "one_day_max_gain_pct": one, "one_day_share_pct": share,
             "flag_start": b.day(p), "flag_sessions": pt["flag_sessions"], "depth_pct": pt["depth_pct"],
             "flag_low_on": pt["flag_low_on"], "flag_vol_mult": flag_mult, "tight": tight, "contraction": con}
    return blockers, tags, facts


def _quiet_before(b: X.Bars, lo: int) -> dict:
    """Stage before the low and the base count (TTLAC p.140: quiet in Stage 1). Facts, never a cut."""
    from sepa import base_count, stage
    df = b.df.iloc[:lo]
    try:
        st = stage.classify(df)
    except Exception:                                           # noqa: BLE001 — a fact, never a fail
        st = None
    try:
        bc = base_count.count_bases(df)
    except Exception:                                           # noqa: BLE001
        bc = None
    return {"stage_before_low": (st or {}).get("stage"), "bases_before_low": (bc or {}).get("count")
            if isinstance(bc, dict) else None}


def _weekly_close_spread(b: X.Bars, closed, p: int) -> Optional[float]:
    from sepa.short_term import bars as BR
    wk = BR.weeks(closed if isinstance(closed, dict) else b.df)
    start = b.days[p].isoformat()
    cl = [w["c"] for w in wk if w["kind"] == BR.KIND_COMPLETE and w["start"] >= start and w["c"] is not None]
    if not cl:
        return None
    m = float(np.mean(cl))
    return (max(cl) - min(cl)) / m * 100 if m else None


def _live_marks(b: X.Bars) -> dict:
    from sepa import power_play, vcp
    out = {}
    try:
        v = vcp.detect(b.df)
        out["live_vcp"] = None if v is None else {k: v.get(k) for k in ("has_base", "pivot_buy_price",
                                                                       "suggested_stop", "n_contractions")}
    except Exception:                                           # noqa: BLE001
        out["live_vcp"] = None
    try:
        pp = power_play.detect(b.df)
        out["live_power_play"] = None if pp is None else {k: pp.get(k) for k in ("is_power_play",
                                                                               "best_40d_gain_pct",
                                                                               "pivot_buy_price",
                                                                               "suggested_stop")}
    except Exception:                                           # noqa: BLE001
        out["live_power_play"] = None
    return out


def read(closed, ctx: Optional[dict] = None) -> dict:
    """The Power Play row for one name: {rule, state, sub, pivot, stop, cross, facts, reasons, tags, ...}."""
    ctx = ctx or {}
    sym = ctx.get("symbol")
    df, _partial, why = X.unpack(closed)
    if df is None or len(df) == 0:
        return X.row(RID, symbol=sym, b=None, state="unreadable", reasons=[why or "no closed bars"])
    b = X.Bars(df)
    stale = X.stale_reason(b, ctx)
    if stale:
        return X.row(RID, symbol=sym, b=b, state="unreadable", reasons=[stale])
    m = X.ma200(b)
    tags = X.ma_tags(m)
    cur = pattern_at(b, b.n - 1)
    base_facts = {"ma200": m, "template": SC.template(b.df, ctx.get("rs"))}
    look = R.param("SST-STATE", "cross_lookback_sessions")
    wins = []
    for j in range(look, -1, -1):
        end = b.n - 1 - j
        if end < 0:
            continue
        pt = cur if j == 0 else pattern_at(b, end)
        if pt["kind"] != "pattern":
            continue
        wins.append({"start": pt["flag_start"], "end": end, "pivot": pt["pivot"], "stop": pt["stop"],
                     "label": f"flag to {b.day(end)}", "pt": pt, "current": j == 0})
    # The split and gap reads span the EARLIEST run low of every window the cross read may pick, not only the
    # current one (refix 2026-12-24, finding WP-2 #2): after a break the current flag restarts on the break day
    # and its run low can sit after the real run, so an earlier window's split day would go unchecked.
    lows = [x["pt"]["low_i"] for x in wins] + ([cur["low_i"]] if cur.get("low_i") is not None else [])
    if lows:
        span_start = min(lows) - _p("run_vol_prior_sessions")
        split = X.split_read(b, span_start, ctx.get("splits"))
        if split["unreadable"]:
            return X.row(RID, symbol=sym, b=b, state="unreadable", facts=base_facts, reasons=[split["reason"]])
        gap = X.gap_read(b, max(span_start, 0), sessions=ctx.get("sessions"))
        if gap["gap"]:
            return X.row(RID, symbol=sym, b=b, state="unreadable", facts=base_facts, reasons=[gap["reason"]])
        if not gap["checked"]:
            tags.append(X.CAL_UNCHECKED_TAG)
    else:
        split = {"possible": []}
    base_facts.update(_live_marks(b))
    cx, prior = X.read_all(wins, b, rule=RID)
    if cx is None:
        facts = {**base_facts, **{k: cur.get(k) for k in ("flag_sessions", "run_sessions", "gain_pct", "depth_pct")}}
        if cur.get("low_i") is not None:
            facts["low"] = {"date": b.day(cur["low_i"]), "price": X.num(b.l[cur["low_i"]])}
            facts.update(_quiet_before(b, cur["low_i"]))
        if cur["kind"] == "forming":
            return X.row(RID, symbol=sym, b=b, state="forming", sub="forming", facts=facts, reasons=[cur["why"]],
                         tags=tags, prior_breakouts=prior)
        sub = "flag_too_long" if cur["kind"] == "too_long" else None
        return X.row(RID, symbol=sym, b=b, state="none", sub=sub, facts=facts, reasons=[cur["why"]], tags=tags,
                     prior_breakouts=prior)
    w = next(x for x in wins if x["end"] == cx["window_end_i"] and x["start"] == cx["window_start_i"])
    blockers, ptags, pfacts = _parts(b, w["pt"])
    nbr = [f"possible split on {s['date']} ({s['ratio']:.2f}×)" for s in split["possible"]]
    state, reasons = X.decide(cx, complete=not blockers, blockers=blockers, no_buy_ready=nbr)
    facts = {**base_facts, **pfacts, **_quiet_before(b, w["pt"]["low_i"]),
             "weekly_close_spread_pct": _weekly_close_spread(b, closed, w["pt"]["flag_start"]),
             "windows_checked": len(wins), "current": cur["kind"]}
    t = tags + ptags + (["possible split"] if nbr else [])
    if state == "ready":
        t += [X.TRIGGER_NOT_HIT, X.WAITING_FOR_DEMAND]
    return X.row(RID, symbol=sym, b=b, state=state, sub="power_play", pivot=cx["pivot"], stop=cx["stop"], cross=cx,
                 facts=facts, reasons=reasons, tags=t, prior_breakouts=prior)


__all__ = ["read", "pattern_at", "RID", "FORTY_TAG", "EARLY_TAG", "DEEP_TAG"]
