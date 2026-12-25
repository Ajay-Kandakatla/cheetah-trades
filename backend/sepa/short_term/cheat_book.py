"""📐 SEPA Short Term — section 3, Cheats, the book version (`SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`; spec
sepa_short_term v2.1 §1.4, §5.1, §5.3).

Sources: TLSW p.243–248; TTLAC p.132–137; VCH 0:10–2:22. The live `setups/cheat.py` and `sepa/cheat.py` differ
(thirds of the last contraction; buys at close + 0.5%, the midpoint or pivot − 1%): NOT edited, never imported here.

  Base high   the highest high of the last `base_lookback_sessions`, `base_age_min_sessions`..`base_age_max_sessions`
              old (a new listing: from `ipo_min_base_sessions`).
  Base low    the lowest low after it; depth `depth_min_pct`..`depth_max_pct` (over `depth_deep_tag_pct` tagged
              "deep: hard markets only"; over `depth_too_deep_pct` "too deep").
  Advance     at least `prior_advance_min_pct` before the high, inside the `prior_advance_max_months` before it (the
              window used is printed; under `prior_advance_min_months` of history it is unknown, never a fail).
  200-day     price above a rising 200-day; a new listing skips it, tagged "new listing", "IPO price not checked".
  Pause       the longest run of recent sessions, `pause_min_sessions`..`pause_max_sessions` long, with a high-to-low
              range of at most `pause_range_max_pct`, starting after the base low. Pivot = its high, stop = its low.
  Location    the middle of the pause within the WHOLE base: lower third Low cheat, middle third Mid cheat, upper
              third Handle (the app's "High cheat"; not a book term).

  Watch = base, 200-day and pause pass. Ready / Buy-ready also need lighter pause volume, a rally off the low (until
  he picks a cut, a pause that starts the session after the base low is "no rally off the low yet"), contraction not
  "no", and the §1.2 rules. Known miss (C21): a pause that undercuts the base low moves the low and drops the name.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from sepa.short_term import contraction as C
from sepa.short_term import cross as X
from sepa.short_term import rules as R
from sepa.short_term import screens as SC

ZONES = {"low": "SST-CH-LOW", "mid": "SST-CH-MID", "handle": "SST-CH-HANDLE"}
ZONE_LABEL = {"low": "Low cheat", "mid": "Mid cheat", "handle": "Handle (the app's 'High cheat')"}
PARAM_RULE = "SST-CH-MID"           # the three cheat rules share one set of numbers (test_sst_core)
NO_RALLY = "no rally off the low yet"
NO_CONTRACTION = "no volatility contraction"
DEEP_TAG = "deep: hard markets only"
SHAKEOUT_TAG = "shakeout"


def _p(name):
    return R.param(PARAM_RULE, name)


def pattern_at(b: X.Bars, end: int, m: dict) -> dict:
    """The cheat ending on session `end`. {kind: none|pattern, why, ...facts}. `m` = the 200-day read at `end`."""
    n = end + 1
    out = {"kind": "none", "why": None, "end": end}
    lb = _p("base_lookback_sessions")
    st = max(0, n - lb)
    pk = X.argmax_first(b.h, st, n)
    age = end - pk
    new = m["new_listing"]
    amin = _p("ipo_min_base_sessions") if new else _p("base_age_min_sessions")
    amax = _p("base_age_max_sessions")
    out.update(high_i=pk, age=age)
    if age < amin or age > amax:
        out["why"] = f"base high {age} sessions old: outside {amin}–{amax}"
        return out
    lo = X.argmin_first(b.l, pk + 1, n)
    depth = (1 - b.l[lo] / b.h[pk]) * 100
    out.update(low_i=lo, depth_pct=float(depth))
    if depth < _p("depth_min_pct"):
        out["why"] = f"base only {depth:.1f}% deep: under {_p('depth_min_pct'):g}%"
        return out
    if depth > _p("depth_too_deep_pct"):
        out["why"] = f"base {depth:.1f}% deep: too deep (over {_p('depth_too_deep_pct'):g}%)"
        return out
    if not X.le(depth, _p("depth_max_pct")):
        out["why"] = f"base {depth:.1f}% deep: over {_p('depth_max_pct'):g}%"
        return out
    hi_day = b.days[pk]
    w0 = X.months_back(hi_day, _p("prior_advance_max_months"))
    wmin = X.months_back(hi_day, _p("prior_advance_min_months"))
    a0 = X.first_index_on_or_after(b, w0)
    adv_lo = float(np.nanmin(b.l[a0:pk + 1]))
    adv = (b.h[pk] / adv_lo - 1) * 100 if adv_lo > 0 else None
    adv_known = b.days[a0] <= wmin
    out.update(advance_pct=adv, advance_from=b.day(a0), advance_known=adv_known)
    if adv is not None and adv < _p("prior_advance_min_pct") and adv_known:
        out["why"] = f"prior advance {adv:.0f}%: under {_p('prior_advance_min_pct'):g}%"
        return out
    if not new and m["rising"] is not None and not (m["above"] and m["rising"]):
        out["why"] = "not above a rising 200-day"
        return out
    kmin, kmax = _p("pause_min_sessions"), _p("pause_max_sessions")
    rmax = _p("pause_range_max_pct")
    best = None
    for k in range(kmin, kmax + 1):
        s = n - k
        if s <= lo:
            break
        q = (1 - float(np.nanmin(b.l[s:n])) / float(np.nanmax(b.h[s:n]))) * 100
        if X.le(q, rmax):
            best = (k, q)
    if best is None:
        out["why"] = f"no pause of {kmin}+ sessions within {rmax:g}% after the base low"
        return out
    k, q = best
    ps = n - k
    ph, pl = float(np.nanmax(b.h[ps:n])), float(np.nanmin(b.l[ps:n]))
    span = b.h[pk] - b.l[lo]
    pos = (X.mid(ph, pl) - b.l[lo]) / span if span > 0 else None
    zone = "low" if pos is not None and pos <= _p("zone_low_max_frac") else (
        "mid" if pos is not None and pos <= _p("zone_mid_max_frac") else "handle")
    out.update(kind="pattern", pause_start=ps, pause_sessions=k, pause_range_pct=q, pivot=ph, stop=pl,
               location=pos, zone=zone)
    return out


def _parts(b: X.Bars, pt: dict) -> tuple:
    pk, lo, ps, end = pt["high_i"], pt["low_i"], pt["pause_start"], pt["end"]
    n = end + 1
    blockers, tags = [], []
    pv = b.vol_per_full(ps, n)
    rest = b.vol_per_full(pk, ps)
    vmult = (pv / rest) if (pv is not None and rest) else None
    if vmult is None:
        blockers.append("pause volume unknown")
    elif not vmult < _p("pause_vol_max_mult"):
        blockers.append(f"pause volume not lighter ({vmult:.2f}×)")
    frac = _p("rally_min_recovered_frac")
    rec = None
    if ps > lo + 1:
        rec = (float(np.nanmax(b.h[lo + 1:ps])) - b.l[lo]) / (b.h[pk] - b.l[lo])
    if frac is None:
        if ps == lo + 1:
            blockers.append(NO_RALLY)
    elif rec is None or rec < frac:
        blockers.append(NO_RALLY)
    con = C.vcp_read(b.c[pk:n])
    if con["answer"] == C.NO:
        blockers.append(NO_CONTRACTION)
    elif con["answer"] == C.UNKNOWN:
        tags.append(f"contraction unknown ({con['reason']})")
    if pt["depth_pct"] > _p("depth_deep_tag_pct"):
        tags.append(DEEP_TAG)
    sw_lows = _swing_lows(b, lo, ps)
    pause_low = float(np.nanmin(b.l[ps:n]))
    if sw_lows and pause_low < sw_lows[-1] and b.c[-1] > sw_lows[-1]:
        tags.append(SHAKEOUT_TAG)
    if not pt["advance_known"]:
        tags.append(f"prior advance not checked: under {_p('prior_advance_min_months')} months of history")
    facts = {"base_high": {"date": b.day(pk), "price": X.num(b.h[pk])},
             "base_low": {"date": b.day(lo), "price": X.num(b.l[lo])},
             "base_age_sessions": pt["age"], "base_depth_pct": pt["depth_pct"],
             "prior_advance_pct": pt["advance_pct"], "prior_advance_from": pt["advance_from"],
             "pause_start": b.day(ps), "pause_sessions": pt["pause_sessions"], "pause_range_pct": pt["pause_range_pct"],
             "pause_vol_mult": vmult, "recovered_before_pause": rec, "sessions_low_to_pause": ps - lo,
             "location": pt["location"], "zone": pt["zone"], "zone_label": ZONE_LABEL[pt["zone"]],
             "contraction": con}
    return blockers, tags, facts


def _swing_lows(b: X.Bars, lo: int, ps: int) -> list:
    """Closing swing lows between the base low and the pause start (the live swing rule) — for the shakeout tag."""
    from sepa import vcp
    import pandas as pd
    if ps - lo <= 1:
        return []
    seg = pd.Series(b.c[lo + 1:ps])
    return [p for _i, p, t in vcp._find_swings(seg, window=R.param("SST-CONTRACTION", "swing_sessions")) if t == "L"]


def read(closed, ctx: Optional[dict] = None) -> dict:
    """The cheat row for one name. `rule` = SST-CH-LOW / -MID / -HANDLE by the pause's location; with no cheat the
    row's rule is SST-CH-MID and its state `none` (or `unreadable`)."""
    ctx = ctx or {}
    sym = ctx.get("symbol")
    df, _partial, why = X.unpack(closed)
    if df is None or len(df) == 0:
        return X.row(PARAM_RULE, symbol=sym, b=None, state="unreadable", reasons=[why or "no closed bars"])
    b = X.Bars(df)
    stale = X.stale_reason(b, ctx)
    if stale:
        return X.row(PARAM_RULE, symbol=sym, b=b, state="unreadable", reasons=[stale])
    m = X.ma200(b)
    tags = X.ma_tags(m)
    if m["new_listing"]:
        tags.append("IPO price not checked")
    base_facts = {"ma200": m, "template": SC.template(b.df, ctx.get("rs"))}
    cur = pattern_at(b, b.n - 1, m)
    look = R.param("SST-STATE", "cross_lookback_sessions")
    wins = []
    for j in range(look, -1, -1):
        end = b.n - 1 - j
        if end < 0:
            continue
        pt = cur if j == 0 else pattern_at(b, end, X.ma200(b, end))
        if pt["kind"] != "pattern":
            continue
        wins.append({"start": pt["pause_start"], "end": end, "pivot": pt["pivot"], "stop": pt["stop"],
                     "label": f"pause to {b.day(end)}", "pt": pt, "current": j == 0, "rule": ZONES[pt["zone"]]})
    # The split and gap reads span the EARLIEST base high of every window the cross read may pick (refix 2026-12-24,
    # finding WP-2 #2, the same fix as the power play): never only the current window's.
    highs = [x["pt"]["high_i"] for x in wins] + ([cur["high_i"]] if cur.get("high_i") is not None else [])
    split = {"possible": []}
    if highs:
        hi0 = min(highs)
        start = X.first_index_on_or_after(b, X.months_back(b.days[hi0], _p("prior_advance_max_months")))
        split = X.split_read(b, start, ctx.get("splits"))
        if split["unreadable"]:
            return X.row(PARAM_RULE, symbol=sym, b=b, state="unreadable", facts=base_facts, reasons=[split["reason"]])
        gap = X.gap_read(b, hi0, sessions=ctx.get("sessions"))
        if gap["gap"]:
            return X.row(PARAM_RULE, symbol=sym, b=b, state="unreadable", facts=base_facts, reasons=[gap["reason"]])
        if not gap["checked"]:
            tags.append(X.CAL_UNCHECKED_TAG)
    cx, prior = X.read_all(wins, b, rule=PARAM_RULE)
    if cx is None:
        facts = {**base_facts, **{k: cur.get(k) for k in ("age", "depth_pct", "advance_pct")}}
        return X.row(PARAM_RULE, symbol=sym, b=b, state="none", facts=facts, reasons=[cur["why"]], tags=tags,
                     prior_breakouts=prior)
    w = next(x for x in wins if x["end"] == cx["window_end_i"] and x["start"] == cx["window_start_i"])
    blockers, ptags, pfacts = _parts(b, w["pt"])
    nbr = [f"possible split on {s['date']} ({s['ratio']:.2f}×)" for s in split["possible"]]
    state, reasons = X.decide(cx, complete=not blockers, blockers=blockers, no_buy_ready=nbr)
    rid = ZONES[w["pt"]["zone"]]
    t = tags + ptags + (["possible split"] if nbr else [])
    if state == "ready":
        t += [X.TRIGGER_NOT_HIT, X.WAITING_FOR_DEMAND]
    facts = {**base_facts, **pfacts, "windows_checked": len(wins), "current": cur["kind"]}
    return X.row(rid, symbol=sym, b=b, state=state, sub=w["pt"]["zone"], pivot=cx["pivot"], stop=cx["stop"],
                 cross=cx, facts=facts, reasons=reasons, tags=t, prior_breakouts=prior)


__all__ = ["read", "pattern_at", "ZONES", "ZONE_LABEL", "NO_RALLY", "NO_CONTRACTION", "DEEP_TAG", "SHAKEOUT_TAG"]
