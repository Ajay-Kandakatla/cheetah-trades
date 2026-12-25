"""📐 SEPA Short Term — section 1, tight contraction (`SST-5W`, `SST-MO`), and the shared contraction read
(`SST-CONTRACTION`) used by Power Play and Cheats (spec sepa_short_term v2.1 §1.4 "The contraction read", §1.5).

THIS IS HIS RESEARCH LAYER, NOT A MINERVINI SCAN. The book basis is narrow (tight weekly closes, TTLAC p.140; tight
closes week to week, TLSW p.203); no monthly rule was found. Every cut here is UNMEASURED, a starting default never
fitted to today's names (his answer 2026-12-24), and is tested only on years not used to write it (§6).

`vcp_read(closes)`  the contraction read: pullbacks from closing swings (the live `vcp._find_swings` rule, imported);
                    from the deepest one on there must be at least `min_pullbacks`, each no larger than the one before.
                    yes / no / unknown — unknown (too few bars, no swing yet) is a tag, never a fail.
`read_5w(closed, ctx)` / `read_mo(closed, ctx)`  one row each; `read(closed, ctx)` → [5-week row, monthly row].
                    Both hand the one cross read (`cross.read_all`) their earlier windows too, each only when it
                    passed its own cut: 5W the look-back weeks, MO the earlier months it compares with [his answer
                    2026-12-24 to HIS CALL #15, "Yes to #3"], so an earlier failed break is history and holds the row.

Bars: only `complete` weeks / months from `bars.weeks` / `bars.months` enter a measure; the developing one is shown
apart. A gap inside a window blanks that window only. Volume is per FULL session.

What a row needs: the listing cut (5-week total range / monthly range against the widest prior month) and price above
a rising 200-day (or the new-listing exception) to be listed at all; then Ready = shrinking ranges + volume dry-up +
an identifiable pivot (and the §1.2 rules, 10% stop included), Buy-ready = all of that + renewed demand (a close above
the pivot on breakout volume). A missing part → Watch, and the row names it.
"""
from __future__ import annotations

import statistics
from datetime import date
from typing import List, Optional

import pandas as pd

from sepa.short_term import bars as BR
from sepa.short_term import cross as X
from sepa.short_term import rules as R

YES, NO, UNKNOWN = "yes", "no", "unknown"


# ── the shared contraction read (SST-CONTRACTION) ──────────────────────────────────────────────────────────────
def vcp_read(closes) -> dict:
    """{answer: yes|no|unknown, pullbacks: [% …] in order, from_deepest: [% …], reason}. `closes` = the closes from
    the start of the base (or flag) to the end of the window; the pause's own high-low range is never added."""
    from sepa import vcp
    mb = R.param("SST-CONTRACTION", "min_bars")
    win = R.param("SST-CONTRACTION", "swing_sessions")
    need = R.param("SST-CONTRACTION", "min_pullbacks")
    tol = R.param("SST-CONTRACTION", "tolerance_pct")
    arr = [float(x) for x in list(closes)]
    out = {"answer": UNKNOWN, "pullbacks": [], "from_deepest": [], "reason": None}
    if len(arr) < mb:
        out["reason"] = f"{len(arr)} bars: under {mb}"
        return out
    swings = vcp._find_swings(pd.Series(arr), window=win)
    if not swings:
        out["reason"] = "no swing yet"
        return out
    seq = [(0, arr[0], "H")] + [s for s in swings if s[0] > 0]
    dep: List[float] = []
    cur = None
    for _i, p, t in seq:
        if t == "H":
            if cur is not None and cur[1] is not None:
                dep.append((1 - cur[1] / cur[0]) * 100)
                cur = (p, None)
            elif cur is None or p > cur[0]:
                cur = (p, None)
        elif cur is not None:
            cur = (cur[0], p if cur[1] is None else min(cur[1], p))
    if cur is not None and cur[1] is not None:
        dep.append((1 - cur[1] / cur[0]) * 100)
    out["pullbacks"] = dep
    if not dep:
        out["reason"] = "no swing yet"
        return out
    k = max(range(len(dep)), key=lambda i: (dep[i], -i))
    tail = dep[k:]
    out["from_deepest"] = tail
    if len(tail) < need:
        out.update(answer=NO, reason=f"{len(tail)} pullback(s) from the deepest on: under {need}")
        return out
    ok = all(tail[i] <= tail[i - 1] + tol for i in range(1, len(tail)))
    out.update(answer=YES if ok else NO, reason=None if ok else "a later pullback is larger than the one before")
    return out


# ── helpers ────────────────────────────────────────────────────────────────────────────────────────────────────
def _range_pct(p: dict) -> Optional[float]:
    h, l, c = X.num(p.get("h")), X.num(p.get("l")), X.num(p.get("c"))
    if h is None or l is None or not c:
        return None
    return (h - l) / c * 100


def _true_ranges(ps: List[dict]) -> List[float]:
    out = []
    for i in range(1, len(ps)):
        pc = ps[i - 1]["c"]
        out.append(max(ps[i]["h"], pc) - min(ps[i]["l"], pc))
    return out


def _spread(cl: List[float]) -> Optional[float]:
    if not cl:
        return None
    m = statistics.fmean(cl)
    return (max(cl) - min(cl)) / m * 100 if m else None


def _idx_span(b: X.Bars, start: str, end: str) -> tuple:
    """[i, j] daily positions of the sessions from `start` to `end` (ISO days, inclusive)."""
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    idx = [i for i, d in enumerate(b.days) if s <= d <= e]
    return (idx[0], idx[-1]) if idx else (None, None)


def _run_up(b: X.Bars, i: int, j: int) -> dict:
    """The low-to-high leg before a window, inside daily span [i, j]: the highest high of the span and the lowest
    low before it. Its volume per full session is the dry-up baseline."""
    if i is None or j is None or j < i:
        return {"low_on": None, "high_on": None, "vol_per_full": None}
    hi = X.argmax_first(b.h, i, j + 1)
    lo = X.argmin_first(b.l, i, hi + 1)
    return {"low_on": b.day(lo), "high_on": b.day(hi), "low": X.num(b.l[lo]), "high": X.num(b.h[hi]),
            "vol_per_full": b.vol_per_full(lo, hi + 1)}


def _pullbacks_hl(b: X.Bars, i: int, j: int) -> List[float]:
    """Each pullback inside daily span [i, j], in order, on daily highs and lows: from a running high to the lowest
    low before a higher high. Display only."""
    out, top, low = [], None, None
    for k in range(i, j + 1):
        if top is None or b.h[k] > top:
            if top is not None and low is not None and low < top:
                out.append((1 - low / top) * 100)
            top, low = b.h[k], None
        else:
            low = b.l[k] if low is None else min(low, b.l[k])
    if top is not None and low is not None and low < top:
        out.append((1 - low / top) * 100)
    return [float(x) for x in out]


def _pivot_facts(b: X.Bars, i: int, j: int) -> dict:
    """Pivot (the window high), the day it was set, its age, times touched, the stop (the window low)."""
    hi = X.argmax_first(b.h, i, j + 1)
    lo = X.argmin_first(b.l, i, j + 1)
    piv, stop = X.num(b.h[hi]), X.num(b.l[lo])
    zone = R.param("SST-PP", "flag_zone_pct")
    touched = sum(1 for k in range(i, j + 1) if piv and b.h[k] >= piv * (1 - zone / 100))
    return {"pivot": piv, "stop": stop, "pivot_set_on": b.day(hi), "pivot_age_sessions": b.n - 1 - hi,
            "pivot_just_set": hi == j, "times_touched": touched, "touch_zone_pct": zone,
            "touch_zone_source": "SST-PP.flag_zone_pct (display only)"}


def _setup(closed, ctx):
    ctx = ctx or {}
    df, _partial, reason = X.unpack(closed)
    if df is None or len(df) == 0:
        return None, ctx, reason or "no closed bars"
    return X.Bars(df), ctx, None


def _unreadable(rule_id, sym, b, why, facts=None):
    return X.row(rule_id, symbol=sym, b=b, state="unreadable", facts=facts, reasons=[why])


def _none(rule_id, sym, b, why, facts=None, tags=None):
    return X.row(rule_id, symbol=sym, b=b, state="none", facts=facts, reasons=[why], tags=tags)


def _trend_gate(m: dict) -> tuple:
    """(listed, tags, why_not) — price above a rising 200-day, or the new-listing exception (tagged). Direction
    unknown is a tag, never a fail."""
    tags = X.ma_tags(m)
    if m["new_listing"]:
        return True, tags, None
    if m["rising"] is None:
        return True, tags, None
    if m["above"] and m["rising"]:
        return True, tags, None
    if not m["above"]:
        return False, tags, "price under the 200-day"
    return False, tags, "200-day not rising"


def _finish(rule_id, sym, b, wins, chosen_facts, ctx, tags, split, gap_tag, history=None):
    """Cross read over the windows, then the §1.2 state. `history` = windows read for their failed breaks only
    (SST-MO's months that missed the cut); they are handed to the same cross read, marked, and never listed as
    `windows_checked`."""
    cx, prior = X.read_all(list(wins) + list(history or []), b, rule=rule_id)
    if cx is None:
        cur = wins[-1]
        return X.row(rule_id, symbol=sym, b=b, state="none", facts={**chosen_facts, **cur["facts"]},
                     reasons=["no current window and no break from an earlier one"], tags=tags,
                     prior_breakouts=prior)
    w = next(x for x in wins if int(x["end"]) == cx["window_end_i"] and int(x["start"]) == cx["window_start_i"])
    blockers = list(w["blockers"])
    nbr = [f"possible split on {p['date']} ({p['ratio']:.2f}×)" for p in split["possible"]]
    state, reasons = X.decide(cx, complete=not blockers, blockers=blockers, no_buy_ready=nbr)
    facts = dict(w["facts"])
    facts.update(chosen_facts)
    facts["windows_checked"] = [{"end": b.day(int(x["end"])), "pivot": x["pivot"], "label": x["label"]} for x in wins]
    t = list(tags) + list(w.get("tags") or [])
    if state == "ready":
        t += [X.TRIGGER_NOT_HIT, X.WAITING_FOR_DEMAND]
    if nbr:
        t += ["possible split"]
    if gap_tag:
        t.append(gap_tag)
    return X.row(rule_id, symbol=sym, b=b, state=state, sub=w["label"], pivot=cx["pivot"], stop=cx["stop"],
                 cross=cx, facts=facts, reasons=reasons, tags=t, prior_breakouts=prior)


# ── section 1a: 5 completed weeks ──────────────────────────────────────────────────────────────────────────────
def read_5w(closed, ctx: Optional[dict] = None) -> dict:
    rid = "SST-5W"
    b, ctx, why = _setup(closed, ctx)
    sym = ctx.get("symbol")
    if b is None:
        return _unreadable(rid, sym, None, why)
    stale = X.stale_reason(b, ctx)
    if stale:
        return _unreadable(rid, sym, b, stale)
    nw = R.param(rid, "weeks")
    atr_n = R.param(rid, "atr_weeks")
    cut = R.param(rid, "total_range_max_pct")
    shrink_n = R.param(rid, "shrink_compare_weeks")
    dry = R.param(rid, "vol_dry_max_mult")
    back_n = R.param(rid, "prior_windows_weeks")

    wk = BR.weeks(closed if isinstance(closed, dict) else b.df, sessions=ctx.get("sessions"))
    dev = [w for w in wk if w["kind"] == BR.KIND_DEVELOPING]
    done = [w for w in wk if w["kind"] != BR.KIND_DEVELOPING]
    m = X.ma200(b)
    listed, tags, why_not = _trend_gate(m)
    developing = dev[-1] if dev else None
    base_facts = {"developing": developing, "ma200": m}

    def window(back: int) -> dict:
        end = len(done) - back
        win = done[end - nw:end] if end - nw >= 0 else []
        pre = done[end - nw - atr_n - 1:end - nw] if end - nw - atr_n - 1 >= 0 else []
        out = {"back": back, "ok": False, "why": None, "weeks": win}
        if len(win) < nw:
            out["why"] = f"{len(win)} completed weeks: under {nw}"
            return out
        bad = [w for w in win if w["kind"] != BR.KIND_COMPLETE]
        if bad:
            out["why"] = f"{bad[0]['kind']}: week of {bad[0]['start']}" + (
                f" ({bad[0]['reason']})" if bad[0].get("reason") else "")
            out["unreadable"] = True
            return out
        hi = max(w["h"] for w in win)
        lo = min(w["l"] for w in win)
        total = (hi - lo) / hi * 100
        atr = None
        if len(pre) == atr_n + 1 and all(w["kind"] == BR.KIND_COMPLETE for w in pre):
            atr = statistics.fmean(_true_ranges(pre))
        ranges = [_range_pct(w) for w in win]
        out.update(total_pct=total, atr=atr, ranges=ranges,
                   ranges_atr=[((w["h"] - w["l"]) / atr) if atr else None for w in win],
                   total_atr=((hi - lo) / atr) if atr else None,
                   closes_spread_pct=_spread([w["c"] for w in win]),
                   higher_lows=sum(1 for i in range(1, len(win)) if win[i]["l"] > win[i - 1]["l"]),
                   higher_lows_of=len(win) - 1, pre_weeks=pre)
        out["ok"] = X.le(total, cut)
        if not out["ok"]:
            out["why"] = f"5-week range {total:.1f}%, over {cut:g}%"
        return out

    cur = window(0)
    if cur.get("unreadable"):
        return _unreadable(rid, sym, b, cur["why"], facts=base_facts)
    if not listed:
        return _none(rid, sym, b, why_not, facts=base_facts, tags=tags)

    wins = []
    for back in range(back_n, -1, -1):
        wv = cur if back == 0 else window(back)
        if not wv["ok"]:
            continue
        i, j = _idx_span(b, wv["weeks"][0]["start"], wv["weeks"][-1]["end"])
        if i is None:
            continue
        pf = _pivot_facts(b, i, j)
        pre = wv["pre_weeks"]
        pi, pj = _idx_span(b, pre[0]["start"], pre[-1]["end"]) if pre else (None, None)
        ru = _run_up(b, pi, pj)
        wvol = b.vol_per_full(i, j + 1)
        vmult = (wvol / ru["vol_per_full"]) if (wvol is not None and ru["vol_per_full"]) else None
        first = wv["ranges"][:shrink_n]
        last = wv["ranges"][-shrink_n:]
        shrinking = (statistics.fmean(last) < statistics.fmean(first)) if (first and last and None not in
                                                                         first + last) else None
        blockers, wtags = [], []
        if shrinking is not True:
            blockers.append("ranges not shrinking" if shrinking is False else "ranges unknown")
        if vmult is None:
            blockers.append("volume unknown")
        elif not vmult < dry:
            blockers.append(f"volume not dried up ({vmult:.2f}×)")
        if pf["pivot"] is None or pf["stop"] is None or not pf["pivot"] > pf["stop"]:
            blockers.append("no identifiable pivot")
        if pf["pivot_just_set"]:
            wtags.append("pivot just set")
        facts = {"weeks": [{k: w[k] for k in ("start", "end", "h", "l", "c", "vol_per_full_session", "sessions_n",
                                              "market_days_n", "half_days_n")} for w in wv["weeks"]],
                 "ranges_pct": wv["ranges"], "ranges_atr": wv["ranges_atr"], "atr_weekly": wv["atr"],
                 "total_range_pct": wv["total_pct"], "total_range_atr": wv["total_atr"],
                 "closes_spread_pct": wv["closes_spread_pct"],
                 "pullbacks_pct": _pullbacks_hl(b, i, j),
                 "higher_lows": wv["higher_lows"], "higher_lows_of": wv["higher_lows_of"],
                 "vol_per_full_session": wvol, "run_up": ru, "vol_vs_run_up": vmult,
                 "shrinking": shrinking, "second_sort": wv["total_atr"], **pf}
        wins.append({"start": i, "end": j, "pivot": pf["pivot"], "stop": pf["stop"],
                     "label": f"window ended {back} week(s) ago" if back else "last 5 completed weeks",
                     "blockers": blockers, "tags": wtags, "facts": facts, "current": back == 0})
    if not wins:
        return _none(rid, sym, b, cur["why"], facts={**base_facts, "total_range_pct": cur.get("total_pct")},
                     tags=tags)
    first_i = min(int(w["start"]) for w in wins)
    split = X.split_read(b, first_i, ctx.get("splits"))
    if split["unreadable"]:
        return _unreadable(rid, sym, b, split["reason"], facts=base_facts)
    return _finish(rid, sym, b, wins, base_facts, ctx, tags, split, None)


# ── section 1b: completed months ───────────────────────────────────────────────────────────────────────────────
def read_mo(closed, ctx: Optional[dict] = None) -> dict:
    rid = "SST-MO"
    b, ctx, why = _setup(closed, ctx)
    sym = ctx.get("symbol")
    if b is None:
        return _unreadable(rid, sym, None, why)
    stale = X.stale_reason(b, ctx)
    if stale:
        return _unreadable(rid, sym, b, stale)
    shown = R.param(rid, "months_shown")
    rw = R.param(rid, "range_window_months")
    mult = R.param(rid, "contraction_max_mult")
    prior_n = R.param(rid, "prior_months")
    dry = R.param(rid, "vol_dry_max_mult")

    mo = BR.months(closed if isinstance(closed, dict) else b.df, sessions=ctx.get("sessions"))
    dev = [x for x in mo if x["kind"] == BR.KIND_DEVELOPING]
    done = [x for x in mo if x["kind"] != BR.KIND_DEVELOPING]
    m = X.ma200(b)
    listed, tags, why_not = _trend_gate(m)
    base_facts = {"developing": dev[-1] if dev else None, "ma200": m}
    need = prior_n + 1
    if len(done) < need:
        return _unreadable(rid, sym, b, f"{len(done)} completed months: under {need}", facts=base_facts)
    use = done[-need:]
    bad = [x for x in use if x["kind"] != BR.KIND_COMPLETE]
    if bad:
        return _unreadable(rid, sym, b, f"{bad[-1]['kind']}: month of {bad[-1]['start']}", facts=base_facts)
    last, prior = use[-1], use[:-1]
    rng = [_range_pct(x) for x in use]
    widest = max(rng[:-1])
    ok = X.le(rng[-1], mult * widest)
    tail = done[-rw:]
    show = done[-shown:]
    facts = {**base_facts,
             "months": [{k: x[k] for k in ("start", "end", "h", "l", "c", "vol_per_full_session", "sessions_n",
                                           "kind")} for x in show],
             "ranges_pct": [_range_pct(x) for x in show],
             "last_range_pct": rng[-1], "widest_prior_range_pct": widest,
             "last_vs_widest": (rng[-1] / widest) if widest else None}
    if all(x["kind"] == BR.KIND_COMPLETE for x in tail) and len(tail) == rw:
        hi, lo = max(x["h"] for x in tail), min(x["l"] for x in tail)
        tr = [_range_pct(x) for x in tail]
        facts.update(total_range_pct=(hi - lo) / hi * 100, closes_spread_pct=_spread([x["c"] for x in tail]),
                     higher_lows=sum(1 for i in range(1, len(tail)) if tail[i]["l"] > tail[i - 1]["l"]),
                     higher_lows_of=len(tail) - 1,
                     stepped_down=all(tr[i] <= tr[i - 1] for i in range(1, len(tr))))
    if not listed:
        return _none(rid, sym, b, why_not, facts=facts, tags=tags)
    if not ok:
        return _none(rid, sym, b, f"last month's range {rng[-1]:.1f}%, over {mult:g}× the widest prior "
                                  f"({widest:.1f}%)", facts=facts, tags=tags)
    i, j = _idx_span(b, last["start"], last["end"])
    if i is None:
        return _unreadable(rid, sym, b, "no daily bars in the last finished month", facts=facts)
    pi, _pj = _idx_span(b, prior[0]["start"], prior[-1]["end"])
    gap = X.gap_read(b, pi if pi is not None else i, j, sessions=ctx.get("sessions"))
    if gap["gap"]:
        return _unreadable(rid, sym, b, gap["reason"], facts=facts)
    split = X.split_read(b, pi if pi is not None else i, ctx.get("splits"))
    if split["unreadable"]:
        return _unreadable(rid, sym, b, split["reason"], facts=facts)
    # [his answer 2026-12-24, HIS CALL #15 "yes"] The earlier months the read already compares with (`prior_months`)
    # are handed to the one cross read too, each only when it passed the monthly cut itself (as 5W's look-back
    # windows), so an earlier month's failed break is history and holds the row (cross.read_all, not forked).
    # [his answer 1, 2026-12-24] Every monthly window holds an earlier break that FAILED inside its own sessions,
    # even one that began before it (`hold_failed_inside`); an earlier month that missed the cut is still read for its
    # break, as history only (`history_only`: never the row's pivot). A fresh month after the failure stands alone.
    wins = []
    for back in range(prior_n, 0, -1):
        k = len(done) - 1 - back
        if k < 0:
            continue
        if _month_passes(done, k, prior_n, mult):
            w = _month_window(b, done[k], done[k - prior_n:k], dry, current=False)
        else:
            w = _history_month(b, done[k])
        if w is not None:
            wins.append(w)
    wins.append(_month_window(b, last, prior, dry, current=True))
    for w in wins:
        if not w.get("history_only"):
            w["hold_failed_inside"] = True
    return _finish(rid, sym, b, [w for w in wins if not w.get("history_only")], facts, ctx, tags, split,
                   None if gap["checked"] else X.CAL_UNCHECKED_TAG, history=[w for w in wins if w.get("history_only")])


def _month_passes(done: List[dict], k: int, prior_n: int, mult: float) -> bool:
    """Month `done[k]` passed the monthly cut against its own `prior_n` completed months before it (all complete)."""
    if k - prior_n < 0:
        return False
    use = done[k - prior_n:k + 1]
    if any(x["kind"] != BR.KIND_COMPLETE for x in use):
        return False
    rng = [_range_pct(x) for x in use]
    if any(r is None for r in rng):
        return False
    return X.le(rng[-1], mult * max(rng[:-1]))


def _history_month(b: X.Bars, month: dict) -> Optional[dict]:
    """An earlier COMPLETE month that missed the monthly cut, for the cross read as history only [his answer 1,
    2026-12-24]: its high is the level a break is measured against, its low the stop. It never decides the row (no
    blockers, no facts). None for a month that is not complete or has no daily bars."""
    if month.get("kind") != BR.KIND_COMPLETE:
        return None
    i, j = _idx_span(b, month["start"], month["end"])
    piv, stop = X.num(month.get("h")), X.num(month.get("l"))
    if i is None or piv is None or stop is None or not piv > stop:
        return None
    return {"start": i, "end": j, "pivot": piv, "stop": stop, "label": f"month of {month['start'].rsplit('-', 1)[0]}",
            "blockers": [], "tags": [], "facts": {}, "current": False, "history_only": True}


def _month_window(b: X.Bars, last: dict, prior: List[dict], dry: float, current: bool) -> Optional[dict]:
    """One monthly window for the cross read: pivot / stop = the month's high / low, its blockers and facts. None
    when the month has no daily bars (an earlier month only: the current one is checked before)."""
    i, j = _idx_span(b, last["start"], last["end"])
    if i is None:
        return None
    pi, pj = _idx_span(b, prior[0]["start"], prior[-1]["end"]) if prior else (None, None)
    pf = {"pivot": X.num(last["h"]), "stop": X.num(last["l"])}
    hi_i = next((k for k in range(i, j + 1) if b.h[k] == last["h"]), j)
    pf.update(pivot_set_on=b.day(hi_i), pivot_age_sessions=b.n - 1 - hi_i, pivot_just_set=hi_i == j)
    ru = _run_up(b, pi, pj)
    wvol = b.vol_per_full(i, j + 1)
    vmult = (wvol / ru["vol_per_full"]) if (wvol is not None and ru["vol_per_full"]) else None
    blockers, wtags = [], []
    if vmult is None:
        blockers.append("volume unknown")
    elif not vmult < dry:
        blockers.append(f"volume not dried up ({vmult:.2f}×)")
    if pf["pivot"] is None or pf["stop"] is None or not pf["pivot"] > pf["stop"]:
        blockers.append("no identifiable pivot")
    if pf["pivot_just_set"]:
        wtags.append("pivot just set")
    wfacts = {**pf, "vol_per_full_session": wvol, "run_up": ru, "vol_vs_run_up": vmult, "shrinking": True}
    return {"start": i, "end": j, "pivot": pf["pivot"], "stop": pf["stop"],
            "label": f"month of {last['start'].rsplit('-', 1)[0]}", "blockers": blockers, "tags": wtags,
            "facts": wfacts, "current": current}


def read(closed, ctx: Optional[dict] = None) -> List[dict]:
    """[5-week row, monthly row] — two independent rows; a name may be in both."""
    return [read_5w(closed, ctx), read_mo(closed, ctx)]


__all__ = ["vcp_read", "read", "read_5w", "read_mo", "YES", "NO", "UNKNOWN"]
