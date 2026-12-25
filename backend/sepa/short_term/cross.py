"""📐 SEPA Short Term — has the trigger been hit, and which state may the row take (spec sepa_short_term v2.1 §1.2,
§5.2, §5.3, WP-2).

`read(windows, closed)` is the ONE cross read for sections 1–3. A window is a pattern the detector found ending on
some closed session: {start, end, pivot, stop, ...} with `start` / `end` integer positions in the closed frame. The
pivot of a window always comes from sessions BEFORE the break: the detector re-runs the pattern ending on each of the
last `SST-STATE.cross_lookback_sessions` sessions and hands every pattern it found here, oldest first.

Cross states (searched over EVERY closed bar from the end of the window to the last one, not just the last five):
  not_crossed       no high or close above the pivot since the window ended            → may be Ready
  touched           traded above it, never closed above (a stop order would have filled) → Watch
  crossed           first close above, with its date, and the last close still above     → Buy-ready if recent
  crossed_and_lost  crossed, last close back at or under the pivot                       → Watch
  stop_broken       before a cross: a close under the stop; after one: any trade at or under it. Outranks the rest.

Which window wins: the EARLIEST cross wins and its pivot is frozen; a later look-back day cannot replace it. One
exception: a window that starts after that cross is a new setup, judged alone. An earlier window that broke its stop
before any cross is dropped (a cross after a broken stop is no break of that pattern). On a tie (several windows
first crossed on the same session) the window that ended last before the break is the one frozen: the pattern as it
stood when it broke. With no cross, the CURRENT window (`current: True`) is judged alone; a stale earlier
window never outlives it. Only a cross freezes a pivot: an intraday poke (`touched`) is reported when the window that
saw it is the one judged.

Earlier failed breakouts [his answer 2026-12-24 evening: "retain earlier failed breakouts separately from fresh
setups"]: when the earliest cross belongs to an EARLIER window (not `current`) and that break has since failed
(`crossed_and_lost`, or `stop_broken` after the cross), it no longer decides the row. It is kept in a separate
`prior_breakouts` list — {rule, pivot, stop, window_end, first_cross, outcome: crossed_and_lost | stopped, failed_on}
— and every window that first crossed on that same session (the same break) leaves the candidates; the rest are
judged again by the same rule, so the row's state describes the FRESH setup. Every earlier window whose break BROKE
(its first cross) on or after the winner's start (for SST-MO: the last month's start) and has since failed (and, when
the winner has crossed, broke before its own cross) is listed too, even behind an older cross that
still holds (`_later_failed`, fix 2026-12-24 late night: CBOE SST-CH-MID 2026-08-03 read Ready). History only: an entry never makes a
row Ready or Buy-ready and never hides a fresh setup. An earlier cross still holding (`crossed`) keeps the row
crossed / extended: that is no fresh setup. The current window's own failed cross stays its state (Watch). Every
entry is read from closed bars up to the as-of session, so the list cannot hold a later bar.
A window that wins but still HOLDS a failed break (it started on or before that break's cross session — wherever
it ended: the same pause or flag re-read with the failed day inside, or a weekly / look-back window that ended
before the break and so never saw it) is shown with its own pivot and reasons, and never above Watch: reason
"holds the breakout of DATE that failed on DATE". Only a pattern that starts after the failed cross is a new setup
— the §1.2 "new pattern" test, reused, no new number. The same read serves every section (5W, MO, PP, cheats).

Two window marks, set by the MONTHLY read only (SST-MO) [his answer 1, 2026-12-24: "hold Watch when an earlier
breakout fails inside the candidate month's actual base window, even if the breakout began before it. Preserve the
earlier failed event; a genuinely fresh base starting after failure may independently qualify"]:
  * `hold_failed_inside: True` on a window: it ALSO holds an earlier failed break whose FAILURE session falls inside
    its own [start, end], wherever that break began (`_failed_inside`). A break that failed before the window began
    never holds it; a pattern that starts after the failure is a fresh setup.
  * `history_only: True` on a window: an earlier month that did not pass the monthly cut. It is never a candidate
    (it never sets the row's pivot, stop or state); its break, when it failed, is history and may hold the winner
    by the two rules above (BMBL: October's 6.00 high, a deal-gap month, broke 11-12 and failed 11-13).
No other section sets either mark, so their reads are the same call as before.

`decide(...)` turns the cross read into the row state by the §1.2 table: Buy-ready needs the break at most
`recent_breakout_max_sessions` ago, never lost since, not extended (SST-F2: % and R), the stop close enough (SST-F6)
and breakout volume over the floor; Ready needs `not_crossed`, the close inside the near-pivot window and the stop close
enough. Every block is printed as a reason. The eligibility caps (deal, market, spread, switches) are WP-4's
`filters.cap`; repeating the F2 / F6 tests there is harmless.

Also here, shared by the detectors: the closed-frame unpacking, per-full-session volume, the 200-day read, the split
read (§5.3) and the daily gap read. Every number comes from `rules.param`; none is typed in this file.
"""
from __future__ import annotations

import math
import statistics
from datetime import date
from typing import Iterable, List, Optional

import numpy as np
import pandas as pd

from sepa.short_term import rules as R

NOT_CROSSED = "not_crossed"
TOUCHED = "touched"
CROSSED = "crossed"
CROSSED_AND_LOST = "crossed_and_lost"
STOP_BROKEN = "stop_broken"
CROSS_STATES = (NOT_CROSSED, TOUCHED, CROSSED, CROSSED_AND_LOST, STOP_BROKEN)

FALLING_200_TAG = "200-day still falling"
NEW_LISTING_TAG = "new listing"
DIR_UNKNOWN_TAG = "200-day direction unknown"
CAL_UNCHECKED_TAG = "calendar not checked"
WAITING_FOR_DEMAND = "waiting for demand"
TRIGGER_NOT_HIT = "Trigger not hit"


def _st(name: str):
    return R.param("SST-STATE", name)


# ── small readers ──────────────────────────────────────────────────────────────────────────────────────────────
def num(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def mid(a: float, b: float) -> float:
    """The middle of two prices (no literal: the mean of the pair)."""
    return statistics.fmean([a, b])


def le(x: float, lim: float) -> bool:
    """x ≤ lim, with exact equality surviving float noise ("exactly 10% passes")."""
    return x <= lim or math.isclose(x, lim)


def unpack(closed):
    """(frame, partial, reason) from a `bars.closed(...)` result or a bare closed frame."""
    if isinstance(closed, dict):
        return closed.get("closed"), closed.get("partial"), closed.get("reason")
    return closed, None, None


def days_of(df) -> List[date]:
    """The stored day of every bar (the date part of the stamp, never an ET conversion)."""
    return [ts.date() for ts in pd.DatetimeIndex(df.index)]


def half_days() -> set:
    """The app's half-day table, as read by `bars` (one source)."""
    from sepa.short_term import bars
    return {bars._as_date(d) for d in bars._half_days()}


class Bars:
    """Arrays of one closed frame: o h l c v as floats (NaN kept), the stored days, and the full-session mask."""

    def __init__(self, df: pd.DataFrame, halves: Optional[Iterable] = None):
        self.df = df
        self.o = df["open"].astype(float).to_numpy()
        self.h = df["high"].astype(float).to_numpy()
        self.l = df["low"].astype(float).to_numpy()
        self.c = df["close"].astype(float).to_numpy()
        self.v = df["volume"].astype(float).to_numpy()
        self.days = days_of(df)
        from sepa.short_term import bars as BR
        hd = half_days() if halves is None else {BR._as_date(d) for d in halves}
        self.full = [d not in hd for d in self.days]
        self.n = len(df)

    def day(self, i: Optional[int]) -> Optional[str]:
        return None if i is None else self.days[i].isoformat()

    def vol_per_full(self, i: int, j: int) -> Optional[float]:
        """Mean volume of the FULL sessions in [i, j). None when there is no full session, or a full session's
        volume is missing or zero — unknown, never a fail (spec §1.5)."""
        i = max(i, 0)
        vals = [self.v[k] for k in range(i, j) if self.full[k]]
        if not vals or any((not math.isfinite(x)) or x <= 0 for x in vals):
            return None
        return float(statistics.fmean(vals))

    def breakout_vol(self, i: int) -> dict:
        """Volume of session `i` against the average of the full sessions among the prior
        `breakout_vol_avg_sessions` (spec §1.2 "its prior 50-session average"). A half day, a zero or missing volume,
        or a short history → unknown."""
        k = _st("breakout_vol_avg_sessions")
        out = {"ratio": None, "known": False, "reason": None}
        if not self.full[i]:
            out["reason"] = "half day"
            return out
        dv = self.v[i]
        if not math.isfinite(dv) or dv <= 0:
            out["reason"] = "no volume on the breakout day"
            return out
        if i - k < 0:
            out["reason"] = "short history before the breakout"
            return out
        base = self.vol_per_full(i - k, i)
        if base is None:
            out["reason"] = "prior volume unknown"
            return out
        out.update(ratio=float(dv / base), known=True)
        return out


def ma200(b: Bars, end: Optional[int] = None) -> dict:
    """The 200-day at session `end` (default the last): {value, prev, rising, price, above, new_listing, known,
    reason}. Under `ma_long_sessions` bars it does not exist (new listing: the rule is skipped and tagged). With the
    average but fewer than `ma200_rise_sessions` sessions of it, its direction is unknown and the row says so."""
    end = b.n - 1 if end is None else end
    n = end + 1
    long_n = _st("ma_long_sessions")
    back = _st("ma200_rise_sessions")
    out = {"value": None, "prev": None, "rising": None, "price": num(b.c[end]) if n else None, "above": None,
           "new_listing": False, "known": False, "reason": None}
    if n < long_n:
        out.update(new_listing=True, reason=f"{n} bars: under {long_n}, no 200-day yet")
        return out
    ma = pd.Series(b.c[:n]).rolling(long_n).mean().to_numpy()
    out["value"] = num(ma[-1])
    out["above"] = bool(out["price"] is not None and out["value"] is not None and out["price"] > out["value"])
    if n < long_n + back:
        out["reason"] = f"{n} bars: the 200-day exists but its direction is unknown"
        return out
    out["prev"] = num(ma[-(back + 1)])
    if out["value"] is not None and out["prev"] is not None:
        out["rising"] = bool(out["value"] > out["prev"])
        out["known"] = True
    return out


def ma_tags(m: dict) -> List[str]:
    """Tags every row carries about the 200-day (spec §1.2 C6, §5.3)."""
    if m["new_listing"]:
        return [NEW_LISTING_TAG]
    if m["rising"] is None:
        return [DIR_UNKNOWN_TAG]
    if m["above"] and m["rising"] is False:
        return [FALLING_200_TAG]
    return []


def _day(x) -> date:
    from sepa.short_term import bars as BR
    return BR._as_date(x)


def _days_text(ds: list) -> str:
    return ", ".join(d.isoformat() for d in ds) if len(ds) <= 1 else f"{ds[0].isoformat()} … {ds[-1].isoformat()} ({len(ds)})"


STALE = "stale"


def stale_reason(b: Optional[Bars], ctx: Optional[dict]) -> Optional[str]:
    """'stale: …' when the last closed bar is older than `ctx['session']` (the last completed session), else None
    (refix 2026-12-24, finding WP-2/WP-4 #1). Sections 1–3 count "sessions ago" from the end of the frame, so an old
    frame would read as a fresh break; such a name is `unreadable` (counted, never listed). No session → not checked
    (a study or a test hands the bars it means)."""
    s = (ctx or {}).get("session")
    if s is None or b is None or not b.n:
        return None
    try:
        sd = _day(s)
    except (TypeError, ValueError):
        return None
    last = b.days[-1]
    if last < sd:
        return f"{STALE}: last closed bar {last.isoformat()} is older than the last session {sd.isoformat()}"
    return None


def split_read(b: Bars, start: int, splits: Optional[list], end: Optional[int] = None) -> dict:
    """Splits in the bars a detector reads, sessions (start, end] (spec §5.3).

    * a one-day close ratio at or past `split_cliff_ratio` either way → unreadable (the cache guard's own line);
    * a split on file (si_share_basis rows: execution_date, split_from, split_to) on the day of a jump that it
      explains — the observed ratio is nearer the split's price ratio than to no move at all → unreadable;
    * a jump over `split_flag_up_ratio` or under `split_flag_down_ratio` with no split on file → 'possible split'
      flag; such a row is never Buy-ready.
    """
    end = b.n - 1 if end is None else end
    cliff = R.param("SST-STATE", "split_cliff_ratio")
    up = R.param("SST-STATE", "split_flag_up_ratio")
    down = R.param("SST-STATE", "split_flag_down_ratio")
    on_file = {}
    for r in splits or []:
        try:
            d = _day(r.get("execution_date"))
            fr, to = float(r.get("split_from")), float(r.get("split_to"))
        except (TypeError, ValueError, AttributeError):
            continue
        if fr > 0 and to > 0 and fr != to:
            on_file[d] = fr / to
    out = {"unreadable": False, "reason": None, "possible": []}
    for i in range(max(start, 0) + 1, end + 1):
        a, z = b.c[i - 1], b.c[i]
        if not (math.isfinite(a) and math.isfinite(z)) or a <= 0 or z <= 0:
            continue
        r = z / a
        if r >= cliff or r <= 1 / cliff:
            out.update(unreadable=True, reason=f"a {r:.2f}× one-day move on {b.day(i)}: a split cliff")
            return out
        exp = on_file.get(b.days[i])
        if exp is not None and abs(math.log(r) - math.log(exp)) < abs(math.log(r)):
            out.update(unreadable=True, reason=f"split on file on {b.day(i)}: the history is not adjusted")
            return out
        if r > up or r < down:
            out["possible"].append({"date": b.day(i), "ratio": float(r)})
    return out


def gap_read(b: Bars, start: int, end: Optional[int] = None, sessions=None) -> dict:
    """Missing or extra daily sessions in [start, end]. {gap, reason, checked}. Outside the app's holiday table the
    span is not checked (tag 'calendar not checked'); a study passes `sessions`."""
    from sepa.short_term import bars as BR
    end = b.n - 1 if end is None else end
    start = max(start, 0)
    if end < start:
        return {"gap": False, "reason": None, "checked": True}
    md = BR.market_days(b.days[start], b.days[end], sessions=sessions)
    if md is None:
        return {"gap": False, "reason": None, "checked": False}
    have = set(b.days[start:end + 1])
    want = set(md)
    miss = sorted(want - have)
    extra = sorted(have - want)
    if miss:
        return {"gap": True, "reason": "data_gap: missing session(s) " + _days_text(miss),
                "checked": True}
    if extra:
        return {"gap": True, "reason": "data_gap: bar on a closed day " + _days_text(extra),
                "checked": True}
    return {"gap": False, "reason": None, "checked": True}


# ── the cross read ─────────────────────────────────────────────────────────────────────────────────────────────
def _judge(w: dict, b: Bars) -> dict:
    P, S = num(w.get("pivot")), num(w.get("stop"))
    end = int(w["end"])
    after = range(end + 1, b.n)
    out = {"state": NOT_CROSSED, "first_cross_i": None, "touched_i": None, "stop_broken_i": None,
           "lost_since_i": None, "broken_before_cross": False}
    if P is None:
        return out
    cr = next((i for i in after if b.c[i] > P), None)
    if cr is None:
        sb = next((i for i in after if S is not None and b.c[i] < S), None)
        if sb is not None:
            out.update(state=STOP_BROKEN, stop_broken_i=sb)
        else:
            t = next((i for i in after if b.h[i] > P), None)
            if t is not None:
                out.update(state=TOUCHED, touched_i=t)
        return out
    out["first_cross_i"] = cr
    pre = next((i for i in range(end + 1, cr) if S is not None and b.c[i] < S), None)
    out["broken_before_cross"] = pre is not None
    post = next((i for i in range(cr + 1, b.n) if S is not None and b.l[i] <= S), None)
    out["lost_since_i"] = next((i for i in range(cr + 1, b.n) if b.c[i] <= P), None)
    if pre is not None or post is not None:
        out.update(state=STOP_BROKEN, stop_broken_i=pre if pre is not None else post)
    elif b.c[-1] > P:
        out["state"] = CROSSED
    else:
        out["state"] = CROSSED_AND_LOST
    return out


def _bars(closed) -> Optional[Bars]:
    if isinstance(closed, Bars):
        return closed
    df, _p, _r = unpack(closed)
    if df is None or len(df) == 0:
        return None
    return Bars(df)


FAILED_STATES = (CROSSED_AND_LOST, STOP_BROKEN)
HOLDS_FAILED = "holds the breakout of"
PRIOR_LOST = CROSSED_AND_LOST
PRIOR_STOPPED = "stopped"


def _failed_cross(j: dict) -> bool:
    """A window that crossed (no stop broken before it) and has since failed: closed back at or under the pivot, or
    traded at or under the stop after the break."""
    return j["first_cross_i"] is not None and not j["broken_before_cross"] and j["state"] in FAILED_STATES


def _fail_i(j: dict) -> Optional[int]:
    """The session a failed cross failed: the stop session when it was stopped, else the first close back under."""
    return j["stop_broken_i"] if j["state"] == STOP_BROKEN else j["lost_since_i"]


def _prior_entry(w: dict, j: dict, b: Bars, rule: Optional[str]) -> dict:
    stopped = j["state"] == STOP_BROKEN
    return {"rule": w.get("rule") or rule, "pivot": num(w.get("pivot")), "stop": num(w.get("stop")),
            "window_end": b.day(int(w["end"])), "first_cross": b.day(j["first_cross_i"]),
            "outcome": PRIOR_STOPPED if stopped else PRIOR_LOST, "failed_on": b.day(_fail_i(j))}


def _entry(w: dict, j: dict, b: Bars, rule: Optional[str], e: int) -> dict:
    """A `prior` entry with its two private positions (dropped before the list is returned)."""
    return {**_prior_entry(w, j, b, rule), "_cross_i": e, "_fail_i": _fail_i(j)}


def _pick(cands: list, prior: Optional[list] = None, b: Optional[Bars] = None, rule: Optional[str] = None
          ) -> Optional[tuple]:
    """The earliest CROSS wins and its pivot is frozen; windows that start after that cross are a new setup, judged
    alone (recursively). With no cross, the current window is judged alone. With no cross and no current window,
    the newest window is kept only when it was `touched` (the trigger traded intraday before the pattern ended);
    a stale `not_crossed` window never outlives the current read.

    An earliest cross that belongs to an EARLIER (not current) window and has failed is appended to `prior` (when a
    list is given) and leaves the candidates with every window that first crossed on that session; the rest are
    judged again, so it never decides the row [his answer 2026-12-24 evening]."""
    ev = [(j["first_cross_i"], -int(w["end"]), k) for k, (w, j) in enumerate(cands)
          if j["first_cross_i"] is not None and not j["broken_before_cross"]]
    if not ev:
        cur = [(w, j) for w, j in cands if w.get("current")]
        if cur:
            return cur[-1]
        if cands and cands[-1][1]["state"] == TOUCHED:
            return cands[-1]
        return None
    e, _neg_end, k = min(ev)
    w0, j0 = cands[k]
    if prior is not None and _failed_cross(j0) and not w0.get("current"):
        prior.append(_entry(w0, j0, b, rule, e))
        rest = [(w, j) for w, j in cands if j["first_cross_i"] != e or j["broken_before_cross"]]
        return _pick(rest, prior, b, rule)
    later = [(w, j) for w, j in cands if int(w["start"]) > e]
    if later:
        r = _pick(later, prior, b, rule)
        if r is not None:
            return r
    return cands[k]


def _later_failed(kept: list, got: tuple, prior: list, b: Bars, rule: Optional[str]) -> None:
    """[fix 2026-12-24 late night] `_pick` records a failed break only when it is the EARLIEST cross. When an older
    cross still holds, `_pick` goes to the windows that start after it and never sees a later look-back window whose
    break failed inside the winner's span (CBOE SST-CH-MID 2026-08-03). Every earlier (not current) window whose break
    BROKE (its first cross) on or after the winner's start (for SST-MO: the last month's start) and has since failed
    joins `prior` (round 3: for a crossed winner, only breaks before its own cross; a break failing after a
    still-holding cross does not hold it): one entry per cross
    session (the tie rule: the window that ended last before the break), sorted by the break, so the hold sees it."""
    s0 = int(got[0]["start"])
    e0 = got[1]["first_cross_i"]
    have = {p["_cross_i"] for p in prior}
    ev = sorted((j["first_cross_i"], -int(w["end"]), k) for k, (w, j) in enumerate(kept)
                if not w.get("current") and _failed_cross(j) and j["first_cross_i"] >= s0
                and (e0 is None or j["first_cross_i"] < e0))
    for e, _neg_end, k in ev:
        if e in have:
            continue
        have.add(e)
        w, j = kept[k]
        prior.append(_entry(w, j, b, rule, e))
    prior.sort(key=lambda p: p["_cross_i"])


def _lost_cross(j: dict) -> bool:
    """A cross that FAILED at some session: `_failed_cross`, or a cross that closed back at or under its pivot and has
    since closed above it again (state `crossed`, `lost_since_i` set) — the break still failed on that session."""
    return _failed_cross(j) or (j["first_cross_i"] is not None and not j["broken_before_cross"]
                                and j["lost_since_i"] is not None)


def _failed_inside(cands: list, got: tuple, prior: list, b: Bars, rule: Optional[str]) -> None:
    """[his answer 1, 2026-12-24; SST-MO only, through `hold_failed_inside`] Every earlier (not current) window whose
    break FAILED inside the winner's own [start, end] joins `prior`, wherever the break began — one entry per cross
    session (the tie rule of `_later_failed`), sorted by the break. A failure inside the window comes before the
    winner's own first cross (a cross is after the window's end), so the PGR 2025-05-01 exception is untouched. A
    break that closed back under and then above again still failed on that session (`_lost_cross`)."""
    s0, e_end = int(got[0]["start"]), int(got[0]["end"])
    have = {p["_cross_i"] for p in prior}
    ev = sorted((j["first_cross_i"], -int(w["end"]), k) for k, (w, j) in enumerate(cands)
                if not w.get("current") and _lost_cross(j) and _fail_i(j) is not None
                and s0 <= _fail_i(j) <= e_end)
    for e, _neg_end, k in ev:
        if e in have:
            continue
        have.add(e)
        w, j = cands[k]
        prior.append(_entry(w, j, b, rule, e))
    prior.sort(key=lambda p: p["_cross_i"])


def _holds(p: dict, w: dict) -> bool:
    """Does window `w` hold the failed break `p`? Its break came on or after the window's start (every section); or,
    for a window marked `hold_failed_inside` (SST-MO), it failed inside the window's [start, end]."""
    s0 = int(w["start"])
    if s0 <= p["_cross_i"]:
        return True
    return bool(w.get("hold_failed_inside")) and p["_fail_i"] is not None and s0 <= p["_fail_i"] <= int(w["end"])


def read_all(windows: List[dict], closed, rule: Optional[str] = None) -> tuple:
    """(cross read of the winning window or None, prior_breakouts). `prior_breakouts` = the earlier windows whose
    break failed, oldest break first (see the module text); it is returned even when no window wins. The detectors
    put it on the row (`row(..., prior_breakouts=)`), never on the cross read. Each entry's rule is its window's
    `rule`, else `rule`."""
    b = _bars(closed)
    if b is None or not windows:
        return None, []
    ws = sorted(windows, key=lambda w: (int(w["end"]), int(w["start"])))
    judged = [(w, _judge(w, b)) for w in ws]
    hist = [(w, j) for w, j in judged if w.get("history_only") and not w.get("current")]
    kept = [(w, j) for w, j in judged
            if not (w.get("history_only") and not w.get("current"))
            and (w.get("current") or not (j["state"] == STOP_BROKEN and
                                          (j["first_cross_i"] is None or j["broken_before_cross"])))]
    prior: List[dict] = []
    got = _pick(kept, prior, b, rule)
    if got is not None:
        _later_failed(kept + hist if hist else kept, got, prior, b, rule)
        if got[0].get("hold_failed_inside"):
            _failed_inside(kept + hist, got, prior, b, rule)
    held = None
    if got is not None:
        inside = [p for p in prior if _holds(p, got[0])]
        held = inside[-1] if inside else None
    prior = [{k: v for k, v in p.items() if k not in ("_cross_i", "_fail_i")} for p in prior]
    if got is None:
        return None, prior
    cx = _shape(got[0], got[1], b)
    cx["holds_failed_breakout"] = None if held is None else {k: held[k] for k in ("first_cross", "failed_on",
                                                                                 "outcome", "pivot")}
    return cx, prior


def read(windows: List[dict], closed, rule: Optional[str] = None) -> Optional[dict]:
    """{state, first_cross, sessions_ago, pivot, stop, window, ...} for the window that wins, or
    None when none does. `windows` = every pattern found on the look-back days, oldest first; the one ending on the
    as-of session (or, for weeks and months, the latest completed window) carries `current: True`. `closed` = a
    `bars.closed(...)` result, a closed frame, or a `Bars`."""
    return read_all(windows, closed, rule)[0]


def _shape(w: dict, j: dict, b: Bars) -> dict:
    P, S = num(w.get("pivot")), num(w.get("stop"))
    last = num(b.c[-1])
    cr = j["first_cross_i"]
    crossed_now = j["state"] in (CROSSED,)
    entry = last if (cr is not None) else P
    risk = (P - S) if (P is not None and S is not None) else None
    out = {
        "state": j["state"],
        "first_cross": b.day(cr),
        "sessions_ago": (b.n - 1 - cr) if cr is not None else None,
        "pivot": P, "stop": S,
        "touched_on": b.day(j["touched_i"]),
        "stop_broken_on": b.day(j["stop_broken_i"]),
        "lost_since_on": b.day(j["lost_since_i"]),
        "last_close": last, "last_date": b.day(b.n - 1),
        "dist_pct": ((last / P - 1) * 100) if (P and last is not None) else None,
        "ext_r": ((last - P) / risk) if (risk is not None and risk > 0 and last is not None) else None,
        "stop_pct": ((entry - S) / entry * 100) if (entry and S is not None) else None,
        "stop_valid": bool(risk is not None and risk > 0),
        "breakout_vol": b.breakout_vol(cr) if cr is not None else None,
        "window": {k: (b.day(v) if k in ("start", "end") else v) for k, v in w.items()
                   if k in ("start", "end", "pivot", "stop", "label")},
        "window_start_i": int(w["start"]), "window_end_i": int(w["end"]),
        "crossed_now": crossed_now,
    }
    return out


def decide(cx: Optional[dict], *, complete: bool, blockers: Optional[List[str]] = None,
           no_buy_ready: Optional[List[str]] = None) -> tuple:
    """(state, reasons) by the §1.2 table. `complete` = every pattern part a Ready / Buy-ready row needs is there;
    `blockers` = the missing parts, printed; `no_buy_ready` = reasons that stop only Buy-ready (e.g. a possible
    split). A pattern always reaches Watch at least: this is called only for a found pattern."""
    reasons: List[str] = list(blockers or [])
    if cx is None:
        return "watch", reasons or ["no pivot"]
    hf = cx.get("holds_failed_breakout")
    if hf:
        reasons.append(f"{HOLDS_FAILED} {hf['first_cross']} that failed on {hf['failed_on']}")
    st = cx["state"]
    P, S = cx["pivot"], cx["stop"]
    stop_max = R.param("SST-F6", "stop_max_pct")
    if st == STOP_BROKEN:
        return "watch", [f"stop already hit on {cx['stop_broken_on']}"] + reasons
    if st == TOUCHED:
        return "watch", [f"traded above ${P:.2f} on {cx['touched_on']}, closed back under"] + reasons
    if st == CROSSED_AND_LOST:
        return "watch", [f"broke out on {cx['first_cross']}, closed back under ${P:.2f}"] + reasons
    if not cx["stop_valid"]:
        reasons.append("no stop under the pivot")
    if st == CROSSED:
        recent = _st("recent_breakout_max_sessions")
        ext_pct_max = R.param("SST-F2", "buy_max_ext_pct")
        ext_r_max = R.param("SST-F2", "ext_max_r")
        vol_min = _st("breakout_vol_mult")
        if cx["sessions_ago"] > recent:
            reasons.append(f"broke out {cx['sessions_ago']} sessions ago")
        if cx["lost_since_on"]:
            reasons.append(f"closed back under ${P:.2f} on {cx['lost_since_on']} since the break")
        ext, er = cx["dist_pct"], cx["ext_r"]
        if (ext is not None and not le(ext, ext_pct_max)) or (er is not None and not le(er, ext_r_max)):
            reasons.append(f"extended {ext:.1f}%, {er:.1f}R" if er is not None else f"extended {ext:.1f}%")
        if cx["stop_pct"] is not None and not le(cx["stop_pct"], stop_max):
            reasons.append(f"stop {cx['stop_pct']:.1f}% away, over {stop_max:g}%")
        bv = cx["breakout_vol"] or {}
        if not bv.get("known"):
            reasons.append("breakout volume unknown")
        elif bv["ratio"] < vol_min:
            reasons.append(f"light volume ({bv['ratio']:.2f}×)")
        reasons += list(no_buy_ready or [])
        if complete and not reasons:
            return "buy_ready", []
        return "watch", reasons
    # not_crossed
    win = _st("ready_window_pct")
    under = -cx["dist_pct"] if cx["dist_pct"] is not None else None
    if under is None or not le(under, win):
        reasons.append(f"{under:.1f}% under the pivot" if under is not None else "distance to the pivot unknown")
    if cx["stop_valid"] and cx["stop_pct"] is not None and not le(cx["stop_pct"], stop_max):
        reasons.append(f"stop {cx['stop_pct']:.1f}% away, over {stop_max:g}%")
    if complete and not reasons:
        return "ready", []
    return "watch", reasons


def row(rule_id: str, *, symbol: Optional[str], b: Optional[Bars], state: str, sub=None, pivot=None, stop=None,
        cross=None, facts=None, reasons=None, tags=None, prior_breakouts=None) -> dict:
    """The row every detector returns (frozen interface + rule_ref, tags, close, close_date, prior_breakouts).
    Refuses an illegal state for its section (spec §1.2, C12). `prior_breakouts` is history only (see `read_all`):
    it is copied, never read for the state."""
    if not R.is_legal(rule_id, state):
        raise ValueError(f"{rule_id} may not return {state}")
    seen = []
    for t in tags or []:
        if t not in seen:
            seen.append(t)
    return {"rule": rule_id, "rule_ref": R.ref(rule_id), "symbol": symbol, "state": state, "sub": sub,
            "pivot": num(pivot), "stop": num(stop), "cross": cross, "facts": facts or {},
            "reasons": list(reasons or []), "tags": seen,
            "close": num(b.c[-1]) if b is not None and b.n else None,
            "close_date": b.day(b.n - 1) if b is not None and b.n else None,
            "prior_breakouts": [dict(p) for p in (prior_breakouts or [])]}


def months_back(d: date, months: int) -> date:
    """`d` moved back `months` calendar months (day clipped to the month's end)."""
    ts = pd.Timestamp(d) - pd.DateOffset(months=int(months))
    return ts.date()


def first_index_on_or_after(b: Bars, d: date) -> int:
    for i, x in enumerate(b.days):
        if x >= d:
            return i
    return b.n


def argmax_first(a: np.ndarray, i: int, j: int) -> int:
    return i + int(np.nanargmax(a[i:j]))


def argmin_first(a: np.ndarray, i: int, j: int) -> int:
    return i + int(np.nanargmin(a[i:j]))


__all__ = ["read", "read_all", "decide", "row", "PRIOR_LOST", "PRIOR_STOPPED", "HOLDS_FAILED", "Bars", "unpack", "num", "mid", "le", "ma200", "ma_tags", "split_read",
           "stale_reason", "STALE",
           "gap_read", "months_back", "CROSS_STATES", "NOT_CROSSED", "TOUCHED", "CROSSED", "CROSSED_AND_LOST",
           "STOP_BROKEN", "FALLING_200_TAG", "NEW_LISTING_TAG", "DIR_UNKNOWN_TAG", "WAITING_FOR_DEMAND",
           "TRIGGER_NOT_HIT", "CAL_UNCHECKED_TAG"]
