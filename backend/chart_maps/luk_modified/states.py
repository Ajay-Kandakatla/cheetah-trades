"""From the formula's outputs to one served row: the five variants, the episode dates, the level and the chart marks.

`formula.py` is the study's file, byte for byte, and decides every gap, slope, zone and direction. This module only joins its
outputs (spec 2026-12-31 §1 and the rulings of the same day):
  * each variant has its own zone; early, confirmed and watch are the formula's S conditions with that zone in place of S's;
  * ND and N hold the same names: a merge (at least DWELL_MIN of the last 5 bars in the zone) and a pass-through, labelled;
  * S, W and D count the bars with a gap of at most 1%; only N and ND need the gap limit in ranges (tau);
  * the invalidation level is the 5-bar low (bull) or high (bear) at the turn bar, and it stays there while the turn lasts.
Pure: no store, no price source, no clock beyond the house market calendar.
"""
from __future__ import annotations

import math
from datetime import date
from functools import lru_cache
from typing import NamedTuple, Optional

import numpy as np

from short_term_cross import engine as E
from short_term_cross import vendor as V

from . import formula as F

VARIANTS = ("ND", "S", "W", "N", "D")
NEED_TAU = ("ND", "N")
STATES = ("watch", "bull_early", "bull_conf", "bear_early", "bear_conf")
MERGE, PASS_THROUGH = "merge", "pass_through"
BULL, BEAR = 1, -1
NO_STATE, NOT_KNOWN = "none", "unknown"
SLOPE_BARS = (F.TURN, F.CONFIRM, F.BACK)


def default_variant(tau) -> str:
    return "S" if tau is None else "ND"


# ── bars ────────────────────────────────────────────────────────────────────────────────────────────────────────
class Bars(NamedTuple):
    """Completed bars with a close, oldest first."""
    days: list
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray                                                                               # noqa: E741
    c: np.ndarray
    v: np.ndarray

    def cut(self, a, z) -> "Bars":
        return Bars(*(x[a:z] for x in self))


def bars_of(df) -> Optional[Bars]:
    """A bar with no finite positive close is no bar, as the study reads them. None when none is left."""
    if df is None or len(df) == 0:
        return None
    raw = df[["open", "high", "low", "close", "volume"]].to_numpy(dtype=np.float64)
    real = np.isfinite(raw[:, 3]) & (raw[:, 3] > 0)
    if not real.any():
        return None
    return Bars([d.date() for d, ok in zip(df.index, real.tolist()) if ok], *raw[real].T)


@lru_cache(maxsize=None)
def _market_days(year: int) -> tuple:
    from catalysts.medical.reaction import is_market_day
    first, last = date(year, 1, 1).toordinal(), date(year, 12, 31).toordinal()
    return tuple(n for n in range(first, last + 1) if is_market_day(date.fromordinal(n)))


def clean_runs(days, closes) -> list:
    """The study's restart rule (`engine.clean_runs`) with each bar numbered by the house market calendar."""
    sessions = [n for y in range(days[0].year, days[-1].year + 1) for n in _market_days(y)]
    return E.clean_runs(np.searchsorted(sessions, [d.toordinal() for d in days], side="right") - 1, closes)


# ── one clean run, read ─────────────────────────────────────────────────────────────────────────────────────────
class Read(NamedTuple):
    bars: Bars
    x: dict                                                           # formula.lines
    st: dict                                                          # formula.states


def read_run(bars: Bars, tau=None) -> Read:
    x = F.lines(bars.h, bars.l, bars.c)
    return Read(bars, x, F.states(x, tau))


def zone_of(st: dict, variant: str) -> np.ndarray:
    """The zone of a variant, from the formula's own zones and dwell counts."""
    if variant in NEED_TAU:
        return st["zone_n"]                                           # ND = its merges and its pass-throughs
    if variant == "S":
        return st["zone"]
    if variant == "W":
        seen = F.count5(st["zone"])
        return F.state(seen >= 1, seen)
    if variant == "D":
        return F.both(st["zone"], F.state(st["dwell"] >= F.DWELL_MIN, st["dwell"]))
    raise ValueError(f"no such variant: {variant}")


def conditions(st: dict, variant: str) -> dict:
    """{state: YES / NO / UNKNOWN at each bar}. Early holds on a confirmed bar too, as in the formula."""
    z = zone_of(st, variant)
    return {"watch": F.both(z, F.opposite(st["up"]), F.opposite(st["down"])),
            "bull_early": F.both(z, st["up"]), "bull_conf": F.both(z, st["up3"]),
            "bear_early": F.both(z, st["down"]), "bear_conf": F.both(z, st["down3"])}


def state_names(cond: dict) -> np.ndarray:
    """One word a bar: confirmed before early, then watch; `unknown` where nothing holds and something cannot be read."""
    out = np.full(cond["watch"].size, NO_STATE, dtype=object)
    out[np.logical_or.reduce([c == F.UNKNOWN for c in cond.values()])] = NOT_KNOWN
    for name in ("watch", "bull_early", "bull_conf", "bear_early", "bear_conf"):
        out[cond[name] == F.YES] = name
    return out


def side_of(name: str) -> int:
    return BULL if name.startswith("bull") else BEAR if name.startswith("bear") else 0


def run_start(s: np.ndarray, i: int) -> int:
    """First bar of the YES stretch that holds at i."""
    while i > 0 and s[i - 1] == F.YES:
        i -= 1
    return i


def turn_bar(r: Read, side: int, i: int) -> int:
    return run_start(r.st["up" if side == BULL else "down"], i)


def level_at(r: Read, side: int, i: int) -> Optional[float]:
    """The 5-bar low (bull) or high (bear) of the turn bar."""
    return num(r.x["low5" if side == BULL else "high5"][turn_bar(r, side, i)])


def dwell_of(st: dict, variant: str) -> np.ndarray:
    return st["dwell_n" if variant in NEED_TAU else "dwell"]


# ── one row ─────────────────────────────────────────────────────────────────────────────────────────────────────
def num(x, dp: int = 6) -> Optional[float]:
    return round(float(x), dp) if x is not None and math.isfinite(x) else None


def _trend_side(r: Read) -> Optional[str]:
    c, e50, slope = r.x["c"][-1], r.x["e50"][-1], F.slope(r.x["e50"], F.BACK)[-1]
    if not (math.isfinite(e50) and math.isfinite(slope)) or c == e50 or slope == 0:
        return None
    return f"{'above' if c > e50 else 'below'}_{'rising' if slope > 0 else 'falling'}"


def context_of(r: Read, qqq_return: Optional[float]) -> dict:
    """What is read beside a state. Numbers and the runner's yes / no; the sector and dollar volume come from the scan."""
    own = V.trailing_return(r.bars.c.tolist(), len(r.bars.days) - 1)
    ran = int(F.former_runner(r.bars.h, r.bars.l)[-1])
    return {"e50_side": _trend_side(r), "rs_qqq_21": None if own is None or qqq_return is None else num(own - qqq_return, 4),
            "vol_ratio_3_50": num(F.volume_recovery(r.bars.v)[-1], 4),
            "former_runner": None if ran == F.UNKNOWN else ran == F.YES, "avg_dollar_vol_50": None, "sector": None}


def shared_of(r: Read) -> dict:
    """The numbers of the last bar that no variant changes."""
    x, per_bar = r.x, lambda e, n: num(100.0 * F.slope(x[e], n)[-1] / n)                       # noqa: E731
    ago = lambda k: num(F.lag(x[k], F.BACK)[-1])                                               # noqa: E731
    return {"bar_date": r.bars.days[-1].isoformat(), "close": num(x["c"][-1]),
            "e9": num(x["e9"][-1]), "e21": num(x["e21"][-1]), "e50": num(x["e50"][-1]), "atr14": num(x["atr"][-1]),
            "gap_pct": num(x["g"][-1]), "gap_pct_5ago": ago("g"), "gap_atr": num(x["G"][-1]), "gap_atr_5ago": ago("G"),
            "slopes": {"e9": {str(n): per_bar("e9", n) for n in SLOPE_BARS}, "e21": {str(n): per_bar("e21", n) for n in SLOPE_BARS},
                       "e50": {str(F.BACK): per_bar("e50", F.BACK)}}}


def variant_row(r: Read, variant: str) -> Optional[dict]:
    """The part of a row that depends on the variant, at the last bar. None when the name is in no state."""
    cond = conditions(r.st, variant)
    names = state_names(cond)
    i, name = len(names) - 1, names[-1]
    if name not in STATES:
        return None
    side, dwell = side_of(name), int(dwell_of(r.st, variant)[i])
    days = r.bars.days
    return {"state": name, "kind": MERGE if dwell >= F.DWELL_MIN else PASS_THROUGH,
            "fresh": bool(i > 0 and names[i - 1] not in (name, NOT_KNOWN)), "dwell": dwell,
            "merge_date": days[run_start(zone_of(r.st, variant), i)].isoformat(),
            "turn_date": days[turn_bar(r, side, i)].isoformat() if side else None,
            "invalidation": level_at(r, side, i) if side else None}


# ── the marks on a chart ────────────────────────────────────────────────────────────────────────────────────────
def marks(r: Read, variant: str, first: int = F.MIN_BARS - 1) -> list:
    """[(bar, kind)] in order, from bar `first` on: the first bar of each zone stretch, the turn bar of each direction that met
    the zone, and the close through both lines that ended it (`formula.invalid`)."""
    zone, names = zone_of(r.st, variant), state_names(conditions(r.st, variant))
    ended = {s: F.invalid(r.st, s) for s in (BULL, BEAR)}
    out, side = set(), 0
    for i in range(first, len(names)):
        if zone[i] == F.YES and run_start(zone, i) == i:
            out.add((i, "merge"))
        if side and ended[side][i]:
            out.add((i, "invalidated"))
            side = 0
        now = side_of(names[i])
        if now:
            side = now
            out.add((turn_bar(r, now, i), "turn_bull" if now == BULL else "turn_bear"))
    return sorted(out)
