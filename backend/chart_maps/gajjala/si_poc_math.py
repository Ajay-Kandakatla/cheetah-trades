"""🎯 POC tracker — the PURE math (2026-11-28, SPEC sipoc rev 2 §3.2, WP be-math).

Ajay 2026-11-28, verbatim: "Create a new tab for POC and track it please.. Just to check if POC is actually working
out... Track them on the SI tab stocks only.."

Scope 🔴 — outside Gajjala's playbook (he never uses POC). Display and measurement only: no push, no alert, no gate, no
sort, no trade. UNMEASURED.

This module holds no I/O, no clock and no project import. Everything it needs is handed in as data: the 🩳 rows, the
per-session facts (`si_poc`), the calendar maps, the cost function (`net_pct`, the house one, never retyped here) and
the bootstrap module (`GS`, whose own floor `GS.MIN_CLUSTERS` the interval functions enforce themselves — no floor is
typed here).

The levels: the prior session's point of control (`poc`) and two comparison levels — the middle of the prior regular
range (`mid`) and another 🩳 name's POC position that day (`shuf`: the next name A–Z lends its POC / close ratio).

Why a WORD is printed only on the SAME name-days: each level enters a different set of name-days, and the house cost
(10 bps + $0.01 a share a side) is several percent of a sub-dollar price, so two levels read on their own name-days
mostly measure which names each one entered. So `reads` (the only place an interval or a verdict exists) compares POC
and a comparison level on the units BOTH carry — the touch on every name-day both have, the hold on the name-days both
entered (same entry price, same cost base). Each level's own numbers (`own`) are counts only.

Why there is NO read of the touch-and-close row (`held`): on name-days where both levels are touched from above,
`close >= higher` implies `close >= lower`, so the lower level holds at least as often by construction; on each
level's own name-days the names differ. Neither is a read of the level. It is counted, never compared.

Every number goes through `num` (finite float, else None) — a missing or non-finite value is None, never 0 or False.
"""
from __future__ import annotations

import math
import statistics
from typing import Callable, Optional

# ── names (every set the tab reads; no threshold lives here) ─────────────────────────────────────────────────────────
LEVELS = ("poc", "mid", "shuf")                      # the tested level and its two comparison levels
PLACEBOS = LEVELS[1:]
METRICS = ("touch", "held", "arm")                   # the scoreboard's three rows
READ_METRICS = ("touch", "arm")                      # the rows that may carry a word — held is counts only [C1]
VA_STATES = ("above", "inside", "below")
SIDES = ("above", "below", "at")
RESULTS = ("held", "lost", "reclaimed", "stayed_under", "untouched_above", "untouched_below", "at_open")
DAY_STATES = ("ok", "pending", "unread", "no_read", "no_trade", "split")
UNIT_STATES = ("ok", "pending", "unread", "no_read", "no_trade", "split", "no_profile")
OPEN_STATES = ("pending", "unread")                  # the only states that keep a listing day from being complete [C5]
ARM_STATES = ("trade", "no_entry", "split", "no_read", "pending", "unread")
ARM_REASONS = ("below_level", "horizon", "no_trade")
VERDICT_WORD = {"measured_edge": "separates", "no_signal": "null", "inverted": "inverted", "no_interval": "too_small"}
LOOKS = len(READ_METRICS) * len(PLACEBOS)            # 4 — derived
FACT_WINDOWS = ("rth", "ext")                        # TRANSPORT — the fact's two profile keys (si_poc.WINDOWS)
FACT_OK = "ok"                                       # TRANSPORT — si_poc.FACT_STATES' terminal states
FACT_NO_TRADE = "no_trade"
TERMINAL_FACTS = (FACT_OK, FACT_NO_TRADE)
TOUCH_KEYS = ("level", "side", "touched", "touch_at", "minutes", "result")
ARM_KEYS = ("state", "entry", "exit", "exit_day", "reason", "gross_pct", "net_pct")


# ── small pure helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def num(x) -> Optional[float]:
    """A finite float, else None (a bool is None)."""
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _pos(x) -> Optional[float]:
    v = num(x)
    return v if v is not None and v > 0 else None


def _round(v: Optional[float], dp) -> Optional[float]:
    if v is None:
        return None
    return round(v, dp) if isinstance(dp, int) and not isinstance(dp, bool) else v


def side_of(open_px, level) -> Optional[str]:
    """The open against a level: above · below · at."""
    o, lv = num(open_px), num(level)
    if o is None or lv is None:
        return None
    return "above" if o > lv else "below" if o < lv else "at"


def va_state(open_px, vah, val) -> Optional[str]:
    """The open against the value area: above VAH · below VAL · else inside (open == VAH is inside)."""
    o, hi, lo = num(open_px), num(vah), num(val)
    if o is None or hi is None or lo is None:
        return None
    return "above" if o > hi else "below" if o < lo else "inside"


def mid_of(high, low, dp) -> Optional[float]:
    """The middle of a range, rounded to `dp`."""
    h, lo = _pos(high), _pos(low)
    if h is None or lo is None:
        return None
    return _round((h + lo) / 2, dp)


def shuffled_level(close_px, donor_poc, donor_close, dp) -> Optional[float]:
    """Another name's POC POSITION carried onto this name: close × donor POC / donor close, rounded to `dp`."""
    c, dp_, dc = _pos(close_px), _pos(donor_poc), _pos(donor_close)
    if c is None or dp_ is None or dc is None:
        return None
    return _round(c * dp_ / dc, dp)


def donor_of(sym, candidates, shift) -> Optional[str]:
    """The name `shift` places after `sym` in the candidates sorted A–Z, cyclic, skipping `sym` itself; None when no
    other name (or a shift that is not a whole number of at least 1)."""
    if not isinstance(sym, str) or isinstance(shift, bool) or not isinstance(shift, int) or shift < 1:
        return None
    others = sorted({c for c in candidates or () if isinstance(c, str) and c != sym})
    if not others:
        return None
    p = sum(1 for c in others if c < sym)                # where sym would sit among the others
    return others[(p + shift - 1) % len(others)]


def ret_pct(a, b) -> Optional[float]:
    """(a / b − 1) × 100."""
    x, y = num(a), _pos(b)
    if x is None or y is None:
        return None
    return (x / y - 1) * 100


def _minutes(hhmm) -> Optional[int]:
    if not isinstance(hhmm, str) or ":" not in hhmm:
        return None
    h, _, m = hhmm.partition(":")
    try:
        return int(h) * 60 + int(m[:2])
    except ValueError:
        return None


def touch_of(path, level, open_px, close_px, *, open_hhmm) -> Optional[dict]:
    """One session's read against ONE level. `path` = `[[hhmm_start, high, low, close], …]` regular bars in time
    order. A touch = some bar with low <= level <= high (a gap through the level with no bar trading at it is not a
    touch); the FIRST such bar is `touch_at`, `minutes` after `open_hhmm`. None when the level, the open or the close is
    not a number above 0, or the path holds no bar."""
    lv, o, c = _pos(level), _pos(open_px), _pos(close_px)
    if lv is None or o is None or c is None or not isinstance(path, (list, tuple)):
        return None
    bars = []
    for b in path:
        if not isinstance(b, (list, tuple)):
            continue
        try:
            h, lo = num(b[1]), num(b[2])
        except IndexError:
            continue
        if h is None or lo is None:
            continue
        bars.append((b[0], h, lo))
    if not bars:
        return None
    hit = next((b for b in bars if b[2] <= lv <= b[1]), None)
    side = side_of(o, lv)
    touch_at = hit[0] if hit is not None else None
    t0, t1 = _minutes(open_hhmm), _minutes(touch_at)
    minutes = (t1 - t0) if t0 is not None and t1 is not None else None
    if side == "at":
        result = "at_open"                                  # at_open
    elif hit is not None and side == "above":
        result = "held" if c >= lv else "lost"       # held / lost
    elif hit is not None:
        result = "reclaimed" if c > lv else "stayed_under"        # reclaimed / stayed_under
    else:
        result = "untouched_above" if side == "above" else "untouched_below"
    return {"level": lv, "side": side, "touched": hit is not None, "touch_at": touch_at, "minutes": minutes,
            "result": result}


# ── the multi-day hold on one level family ──────────────────────────────────────────────────────────────────────────
def _arm(state, entry=None, exit_=None, exit_day=None, reason=None, gross=None, net=None) -> dict:
    return dict(zip(ARM_KEYS, (state, entry, exit_, exit_day, reason, gross, net)))


def hold_arm(days, key, *, net_pct: Callable) -> dict:
    """In at the day-1 open only when it is above the level of `key` in force; out at the first regular close under the
    level in force (`below_level`), else the close of the last day (`horizon`); a day the name did not trade holds,
    and on the last day it closes at the last close on file (`no_trade`). A split or a never-read day inside the hold
    → that state, no numbers (dropped, counted); a pending / unread day → that state. `net_pct(exit, entry)` is the
    caller's cost function."""
    days = [d for d in days or [] if isinstance(d, dict)]
    if not days:
        return _arm("pending")
    d1 = days[0]
    s1 = d1.get("state")
    if s1 in ("no_read", "pending", "unread"):
        return _arm(s1)
    if s1 == "split":
        return _arm("split")
    if s1 != "ok":
        return _arm("no_entry")
    lv1 = _pos((d1.get("levels") or {}).get(key))
    e = _pos(d1.get("open"))
    if lv1 is None or e is None or e <= lv1:
        return _arm("no_entry")
    last_close = None
    n = len(days)
    for i, d in enumerate(days):
        k, last = i + 1, i == n - 1
        s = d.get("state")
        if s == "split":
            return _arm("split")
        if s == "no_read":
            return _arm("no_read")
        if s in OPEN_STATES:
            return _arm(s, entry=e)
        if s not in ("ok", "no_trade"):
            return _arm("unread", entry=e)
        c = _pos(d.get("close")) if s == "ok" else None
        x = reason = None
        if c is not None:
            last_close = c
            lv = _pos((d.get("levels") or {}).get(key))
            if lv is not None and c < lv:
                x, reason = c, "below_level"
            elif last:
                x, reason = c, "horizon"
        elif last:
            if last_close is None:
                return _arm("no_read")
            x, reason = last_close, "no_trade"
        if x is not None:
            return _arm("trade", entry=e, exit_=x, exit_day=k, reason=reason, gross=ret_pct(x, e),
                        net=num(net_pct(x, e)))
    return _arm("unread", entry=e)


# ── the pure join: one unit per 🩳 name-day ─────────────────────────────────────────────────────────────────────────
def _fact(facts, iso, sym) -> Optional[dict]:
    f = ((facts or {}).get(iso) or {}).get(sym) if isinstance(iso, str) else None
    return f if isinstance(f, dict) else None


def _terminal(f) -> bool:
    return isinstance(f, dict) and f.get("retry") is not True and f.get("state") in TERMINAL_FACTS


def _profile(f, window) -> Optional[dict]:
    p = f.get(window) if isinstance(f, dict) and isinstance(window, str) else None
    if not isinstance(p, dict):
        return None
    poc, vah, val = _pos(p.get("poc")), _pos(p.get("vah")), _pos(p.get("val"))
    if poc is None or vah is None or val is None:
        return None
    return {"poc": poc, "vah": vah, "val": val}


def _is_candidate(f, window) -> bool:
    return _terminal(f) and f.get("state") == FACT_OK and _profile(f, window) is not None \
        and _pos(f.get("close")) is not None


def _missing_state(isos, stale) -> str:
    return "no_read" if any(iso in stale for iso in isos) else "unread"


def units(rows, facts, after, ended, stale, *, window, shift, horizon, dp, net_pct: Callable) -> list:
    """Every 🩳 row joined to the facts — one unit per (symbol, listing day), date DESC then symbol A–Z. Data only in,
    data only out. A fact that is missing or `retry` reads `unread` while its session is not in `stale`, and `no_read`
    once it is (terminal — excluded, counted, never holding a listing day open)."""
    facts = facts if isinstance(facts, dict) else {}
    after = after if isinstance(after, dict) else {}
    ended = set(ended or ())
    stale = set(stale or ())
    other_w = next((w for w in FACT_WINDOWS if w != window), None) if window in FACT_WINDOWS else None
    keyed: dict = {}
    first_seen: dict = {}
    for r in rows or []:
        if not isinstance(r, dict) or not isinstance(r.get("date"), str) or not isinstance(r.get("symbol"), str):
            continue
        sym = r["symbol"].upper()
        keyed[(r["date"], sym)] = r
        if sym not in first_seen or r["date"] < first_seen[sym]:
            first_seen[sym] = r["date"]
    cands_cache: dict = {}

    def cands(iso):
        if iso not in cands_cache:
            cands_cache[iso] = sorted(s for s, f in ((facts.get(iso) or {}).items() if isinstance(facts.get(iso), dict)
                                                     else ()) if _is_candidate(f, window))
        return cands_cache[iso]

    def own_levels(sym, iso, f) -> dict:
        """The levels a session hands the next one: its POC / VAH / VAL, its middle, its shuffled level."""
        out = dict.fromkeys(("poc", "vah", "val", "mid", "shuf", "donor"))
        if not _terminal(f) or f.get("state") != FACT_OK:
            return out
        prof = _profile(f, window)
        if prof is not None:
            out.update(prof)
        out["mid"] = mid_of(f.get("high"), f.get("low"), dp)
        donor = donor_of(sym, cands(iso), shift)
        dfact = _fact(facts, iso, donor) if donor else None
        dprof = _profile(dfact, window) if dfact else None
        if dprof is not None:
            out["shuf"] = shuffled_level(f.get("close"), dprof["poc"], dfact.get("close"), dp)
            out["donor"] = donor if out["shuf"] is not None else None
        return out

    out = []
    for (iso, sym) in sorted(sorted(keyed), key=lambda t: t[0], reverse=True):
        nxt = [d for d in (after.get(iso) or []) if isinstance(d, str)]
        f0 = _fact(facts, iso, sym)
        base_state = None
        if not _terminal(f0):
            base_state = _missing_state([iso], stale)
        elif _profile(f0, window) is None or _pos(f0.get("close")) is None:
            base_state = "no_profile"
        lv0 = own_levels(sym, iso, f0) if base_state is None else dict.fromkeys(("poc", "vah", "val", "mid", "shuf",
                                                                                   "donor"))
        other_poc = (_profile(f0, other_w) or {}).get("poc") if base_state is None and other_w else None
        carried = {"poc": lv0["poc"], "mid": lv0["mid"], "shuf": lv0["shuf"], "vah": lv0["vah"], "val": lv0["val"]}
        days = []
        prev_iso, prev_f = iso, f0
        for k in range(1, (horizon if isinstance(horizon, int) and not isinstance(horizon, bool) else 0) + 1):
            date_k = nxt[k - 1] if k - 1 < len(nxt) else None
            fk = _fact(facts, date_k, sym) if date_k else None
            missing = [x for x, ff in ((date_k, fk), (prev_iso, prev_f)) if not _terminal(ff)]
            if date_k is None or date_k not in ended:
                state = "pending"
            elif missing:
                state = _missing_state(missing, stale)
            elif fk.get("state") == FACT_NO_TRADE:
                state = "no_trade"
            elif fk.get("split_pair") is True or prev_f.get("split_prior") is True:
                state = "split"
            else:
                state = "ok"
            in_force = {L: carried[L] for L in LEVELS}
            day = {"k": k, "date": date_k, "state": state, "open": None, "close": None, "va": None, "poc": None,
                   "levels": in_force}
            if state == "ok" and base_state is None:
                o, c = num(fk.get("open")), num(fk.get("close"))
                path = fk.get("path") if isinstance(fk.get("path"), list) else []
                hh0 = path[0][0] if path and isinstance(path[0], (list, tuple)) and path[0] else None
                day.update({"open": o, "close": c, "va": va_state(o, carried["vah"], carried["val"]),
                            "poc": touch_of(path, in_force["poc"], o, c, open_hhmm=hh0)})
            days.append(day)
            if base_state is None and state in ("ok", "split"):
                lk = own_levels(sym, date_k, fk)
                for L in ("poc", "mid", "shuf", "vah", "val"):
                    if lk[L] is not None:
                        carried[L] = lk[L]
            prev_iso, prev_f = date_k, fk
        d1 = None
        if base_state is None and days and days[0]["state"] == "ok":
            f1 = _fact(facts, days[0]["date"], sym)
            o, c = days[0]["open"], days[0]["close"]
            path = f1.get("path") if isinstance(f1.get("path"), list) else []
            hh0 = path[0][0] if path and isinstance(path[0], (list, tuple)) and path[0] else None
            lv_d = {"poc": lv0["poc"], "mid": lv0["mid"], "shuf": lv0["shuf"], "other": other_poc}
            d1 = {"open": o, "close": c, "va": va_state(o, lv0["vah"], lv0["val"]), "ret_oc": ret_pct(c, o)}
            for name, lv in lv_d.items():
                d1[name] = touch_of(path, lv, o, c, open_hhmm=hh0)
        if base_state is None:
            arm = {L: hold_arm(days, L, net_pct=net_pct) for L in LEVELS}
            state = days[0]["state"] if days else "pending"
        else:
            a_state = "no_entry" if base_state == "no_profile" else base_state
            arm = {L: _arm(a_state) for L in LEVELS}
            state = base_state
        out.append({"symbol": sym, "date": iso, "next": nxt[0] if nxt else None, "state": state,
                    "price": _pos(f0.get("close")) if isinstance(f0, dict) else None,
                    "listed_before": first_seen.get(sym, iso) < iso,
                    "levels": {"poc": lv0["poc"], "vah": lv0["vah"], "val": lv0["val"], "other_poc": other_poc,
                               "mid": lv0["mid"], "shuf": lv0["shuf"], "donor": lv0["donor"]},
                    "d1": d1, "days": days, "arm": arm})
    return out


# ── the scoreboard ──────────────────────────────────────────────────────────────────────────────────────────────────
def _rate(k: int, n: int) -> Optional[float]:
    return (k / n) if n else None


def _median(vals) -> Optional[float]:
    return statistics.median(vals) if vals else None


def _mean(vals) -> Optional[float]:
    return statistics.mean(vals) if vals else None


def _pp(ci) -> Optional[list]:
    return [ci[0] * 100, ci[1] * 100] if ci is not None else None


def _uid(u) -> tuple:
    return (u.get("date"), u.get("symbol"))


def _touch(u, L) -> Optional[dict]:
    t = (u.get("d1") or {}).get(L)
    return t if isinstance(t, dict) else None


def _arm_of(u, L) -> dict:
    a = (u.get("arm") or {}).get(L)
    return a if isinstance(a, dict) else {}


def _own(us, complete, clear) -> dict:
    """Each level on its OWN name-days — counts only (no interval, no verdict, no word). Also returns the member sets
    the shared reads are built from."""
    own = {"touch": {}, "held": {}, "arm": {}}
    members = {"touch": {}, "arm": {}}
    for L in LEVELS:
        tu = [u for u in us if u.get("state") == "ok" and u.get("date") in complete
              and _touch(u, L) is not None]
        k = sum(1 for u in tu if _touch(u, L).get("touched") is True)
        own["touch"][L] = {"k": k, "n": len(tu), "rate": _rate(k, len(tu))}
        hu = [u for u in tu if _touch(u, L).get("side") == "above" and _touch(u, L).get("touched") is True]
        kh = sum(1 for u in hu if _touch(u, L).get("result") == "held")
        own["held"][L] = {"k": kh, "n": len(hu), "rate": _rate(kh, len(hu))}
        on = [u for u in us if u.get("date") in clear[L]]
        trades = [u for u in on if _arm_of(u, L).get("state") == "trade"
                  and num(_arm_of(u, L).get("net_pct")) is not None]
        nets = [num(_arm_of(u, L)["net_pct"]) for u in trades]
        reasons = [_arm_of(u, L).get("reason") for u in trades]
        own["arm"][L] = {"n": len(trades), "median": _median(nets), "mean": _mean(nets),
                         "wins": sum(1 for x in nets if x > 0), "stopped": reasons.count("below_level"),
                         "horizon": reasons.count("horizon"), "no_trade": reasons.count("no_trade"),
                         "no_entry": sum(1 for u in on if _arm_of(u, L).get("state") == "no_entry"),
                         "split": sum(1 for u in on if _arm_of(u, L).get("state") == "split"),
                         "no_read": sum(1 for u in on if _arm_of(u, L).get("state") == "no_read")}
        members["touch"][L] = {_uid(u): u for u in tu}
        members["arm"][L] = {_uid(u): u for u in trades}
    return {"own": own, "members": members}


def _read(m, shared, GS) -> dict:
    syms = [u["symbol"] for u in shared]
    dates = [u["date"] for u in shared]
    out = {"n": len(shared), "names": len(set(syms)), "days": len(set(dates)), "poc": None, "other": None,
           "diff": None, "ci_names": None, "ci_days": None, "verdict": "no_interval"}
    if m == "touch":
        ev = [1 if u["_a"].get("touched") is True else 0 for u in shared]
        pl = [1 if u["_b"].get("touched") is True else 0 for u in shared]
        out["poc"], out["other"] = _rate(sum(ev), len(ev)), _rate(sum(pl), len(pl))
        if out["poc"] is not None and out["other"] is not None:
            out["diff"] = (out["poc"] - out["other"]) * 100
        if GS is not None:
            out["ci_names"] = _pp(GS.cluster_delta_ci(ev, syms, pl, syms))
            out["ci_days"] = _pp(GS.cluster_delta_ci(ev, dates, pl, dates))
    else:
        ev = [num(u["_a"]["net_pct"]) for u in shared]
        pl = [num(u["_b"]["net_pct"]) for u in shared]
        out["poc"], out["other"] = _median(ev), _median(pl)
        if out["poc"] is not None and out["other"] is not None:
            out["diff"] = out["poc"] - out["other"]
        mean_diff = {"diff": (_mean(ev) - _mean(pl)) if ev else None, "ci_names": None, "ci_days": None}
        if GS is not None:
            out["ci_names"] = GS.cluster_delta_ci_stat(ev, syms, pl, syms, stat="median")
            out["ci_days"] = GS.cluster_delta_ci_stat(ev, dates, pl, dates, stat="median")
            mean_diff["ci_names"] = GS.cluster_delta_ci(ev, syms, pl, syms)
            mean_diff["ci_days"] = GS.cluster_delta_ci(ev, dates, pl, dates)
        out["mean_diff"] = mean_diff
    if GS is not None:
        out["verdict"] = GS.verdict(out["ci_days"], out["ci_names"])
    return out


def scoreboard(us, *, GS, price_split) -> dict:
    """Everything the tab's ONE scoreboard prints. A listing day is DUE once its day 1 ended and COMPLETE when none of
    its units is pending / unread (a selected sample — the names read first — is never counted). `own` = each level on
    its own name-days, counts only. `reads` = POC vs each comparison level on the SHARED units only, touch and hold;
    there is no read of `held` (see the module docstring). `min_clusters` = the handed `GS.MIN_CLUSTERS`."""
    us = [u for u in us or [] if isinstance(u, dict) and isinstance(u.get("date"), str)
          and isinstance(u.get("symbol"), str)]
    by_day: dict = {}
    for u in us:
        by_day.setdefault(u["date"], []).append(u)
    due = {d for d, rs in by_day.items()
           if any(r.get("days") and isinstance(r["days"][0], dict) and r["days"][0].get("state") != "pending"
                  for r in rs)}
    complete = {d for d in due if not any(r.get("state") in OPEN_STATES for r in by_day[d])}
    clear = {L: {d for d, rs in by_day.items() if not any(_arm_of(r, L).get("state") in OPEN_STATES for r in rs)}
             for L in LEVELS}
    base = _own(us, complete, clear)
    own, members = base["own"], base["members"]
    reads: dict = {}
    for m in READ_METRICS:
        reads[m] = {}
        a_set = members[m]["poc"]
        for p in PLACEBOS:
            b_set = members[m][p]
            shared = []
            for key in sorted(set(a_set) & set(b_set), key=lambda t: (t[1], t[0])):
                u = a_set[key]
                a, b = (_touch(u, "poc"), _touch(u, p)) if m == "touch" \
                    else (_arm_of(u, "poc"), _arm_of(u, p))
                shared.append({"symbol": u["symbol"], "date": u["date"], "_a": a, "_b": b})
            reads[m][p] = _read(m, shared, GS)
    counted = [u for u in us if u.get("state") == "ok" and u["date"] in complete]
    ps = num(price_split)
    price: dict = {"ge": None, "under": None}
    if ps is not None:
        for side, pick in (("ge", lambda x: x >= ps), ("under", lambda x: x < ps)):
            sub = [u for u in us if num(u.get("price")) is not None and pick(num(u["price"]))]
            o = _own(sub, complete, clear)["own"]
            price[side] = {"touch": o["touch"], "held": o["held"],
                           "arm": {L: {"n": o["arm"][L]["n"], "median": o["arm"][L]["median"]} for L in LEVELS}}
    states = {"va": {}, "side": {}, "result": {}}
    for key, field, names in (("va", "va", VA_STATES), ("side", "side", SIDES)):
        for s in names:
            if field == "va":
                sel = [u for u in counted if (u.get("d1") or {}).get("va") == s]
            else:
                sel = [u for u in counted if (_touch(u, "poc") or {}).get("side") == s]
            rets = [num((u.get("d1") or {}).get("ret_oc")) for u in sel]
            rets = [x for x in rets if x is not None]
            states[key][s] = {"n": len(sel), "ret_oc": _median(rets)}
    for s in RESULTS:
        states["result"][s] = {"n": sum(1 for u in counted if (_touch(u, "poc") or {}).get("result") == s)}
    excluded = {s: sum(1 for u in us if u.get("state") == s) for s in UNIT_STATES if s != "ok"}
    return {"n": len(counted), "names": len({u["symbol"] for u in counted}), "days": len({u["date"] for u in counted}),
            "days_due": len(due), "days_complete": len(complete), "days_waiting": len(due) - len(complete),
            "own": own, "reads": reads, "excluded": excluded, "price": price, "price_split": ps, "states": states,
            "looks": LOOKS, "min_clusters": GS.MIN_CLUSTERS if GS is not None else None,
            "interval_ok": GS is not None}
