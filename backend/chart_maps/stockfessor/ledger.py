"""🎓 Stock Fessor — the PURE grader (spec rev 5 §3.5), composed on THE 🏁 walk `gajjala.ledger._walk`. No clock, no I/O.

Two exit rules, BOTH walked on the SAME 1-minute list (`walks`):
  s3_partials  — SF_PARTIALS (his S3: "sell a third at +10%, sell 40% at +20%, and let the rest run"), the rest out at
                 SF_REST_EXIT_ET (his "sell by 10:30");
  video_out_by — no partials, all out at SF_REST_EXIT_ET ("⅔ into the spike" is shown as words, never graded).
Stop = SF_STOP_PCT under the fill; stop-first on a minute that holds both; the fill minute counts for the stop and never
for a target; a minute OPENING through the stop or a target fills at its open [C5]. The +SF_WIN_UP_PCT-before-
−SF_WIN_DOWN_PCT race (his research metric, R8) is ONE more `_walk` to the regular close — never tied to the stop.
Gross % only; costs (`net_pct`) are for the study. COUNTS reach the 🏁, never a % or a win count [C9]. UNMEASURED.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from typing import Optional

from chart_maps.gajjala import ledger as LG
from daytrading.data import ET_RTH_OPEN

from . import rules as SFR

WALK_KEYS = ("rule", "stop_px", "legs", "pct", "r", "metric", "metric_t", "best_pct", "through_t", "final")
LEG_KEYS = ("why", "t", "px", "frac")                          # why ∈ ("stop", "p10", "p20", "rest", "close")
STOP_WHY, REST_WHY, CLOSE_WHY = "stop", "rest", "close"
S3_PARTIALS, VIDEO_OUT_BY = SFR.SF_EXIT_RULES
_HM = "%H:%M"
_INF = float("inf")


def _t(b):
    """A minute bar (t_utc, o, h, l, c) — LG.bars_from_frame's shape — read by name, never by position number."""
    t, *_rest = b
    return t


def _o(b):
    _t0, o, *_rest = b
    return o


def _h(b):
    _t0, _o0, h, *_rest = b
    return h


def _c(b):
    *_rest, c = b
    return c


def _hm(t: datetime) -> str:
    return LG._aware(t).astimezone(LG.ET).strftime(_HM)


def _partials(rule: str) -> tuple:
    if rule == S3_PARTIALS:
        return tuple(SFR.SF_PARTIALS)
    if rule == VIDEO_OUT_BY:
        return ()
    raise ValueError("unknown exit rule")


def _pwhy(p) -> str:
    return f"p{int(p)}"


def _session_bars(bars1: list, session: date) -> tuple:
    """(regular-hours minutes of `session` before its regular close, the session is over = a print at/after that close)."""
    start, end = ET_RTH_OPEN.strftime(_HM), LG.fill_window(session)[1].strftime(_HM)
    reg, over = [], False
    for b in bars1 or ():
        et = LG._aware(_t(b)).astimezone(LG.ET)
        if et.date() != session:
            continue
        hm = et.strftime(_HM)
        if hm >= end:
            over = True
        elif hm >= start:
            reg.append(b)
    return reg, over


def _index_of(seg: list, iso: Optional[str]) -> Optional[int]:
    return next((i for i, b in enumerate(seg) if LG._iso_t(_t(b)) == iso), None)


def walk(entry_px: float, entry_t: datetime, bars1: list, session: date, rule: str = SFR.SF_EXIT_RULE) -> dict:
    """One exit rule (WALK_KEYS). `elig` = regular-hours minutes from the entry minute, before the regular close
    (LG.fill_window(session)[1] — 13:00 on a half day); `j` = the first of them at/after SF_REST_EXIT_ET. Legs = repeated
    LG._walk over elig[:j] with mult = p / SF_STOP_PCT for the next untaken partial (inf after the last); then the rest
    at elig[j]'s open ("rest"), or the last regular close once the session is over ("close"), else not final."""
    partials = _partials(rule)
    fill = LG._D(entry_px)
    stop = fill * (1 - LG._D(SFR.SF_STOP_PCT) / 100)
    risk = fill - stop
    t0 = LG._aware(entry_t)
    reg, over = _session_bars(bars1, session)
    elig = [b for b in reg if LG._aware(_t(b)) >= t0]
    j = next((i for i, b in enumerate(elig) if _hm(_t(b)) >= SFR.SF_REST_EXIT_ET), len(elig))
    seg = elig[:j]
    legs: list = []
    left = Fraction(1)
    pi, k = 0, 0
    while left > 0 and seg and k < len(seg):
        mult = (partials[pi][0] / SFR.SF_STOP_PCT) if pi < len(partials) else _INF
        res = LG._walk({}, seg, k, fill, risk, mult, stop, True)
        e = _index_of(seg, res.get("exit_t"))
        if res.get("outcome") == "loss" and e is not None:
            px = min(LG._D(_o(seg[e])), stop)
            legs.append(_leg(STOP_WHY, _t(seg[e]), px, left))
            left = Fraction(0)
            break
        if res.get("outcome") != "win" or e is None:
            break
        open_m = LG._D(_o(seg[e]))
        legs.append(_leg(_pwhy(partials[pi][0]), _t(seg[e]), max(open_m, _target(fill, risk, mult)), partials[pi][1]))
        left -= partials[pi][1]
        pi += 1
        while pi < len(partials) and _target(fill, risk, partials[pi][0] / SFR.SF_STOP_PCT) <= open_m:
            legs.append(_leg(_pwhy(partials[pi][0]), _t(seg[e]), open_m, partials[pi][1]))
            left -= partials[pi][1]
            pi += 1
        k = e
    if left > 0:
        if j < len(elig):
            legs.append(_leg(REST_WHY, _t(elig[j]), LG._D(_o(elig[j])), left))
            left = Fraction(0)
        elif over and elig:
            legs.append(_leg(CLOSE_WHY, _t(elig[-1]), LG._D(_c(elig[-1])), left))
            left = Fraction(0)
    final = left == 0
    pct = _pct(legs, fill) if final else None
    metric, metric_t = _metric(fill, reg, t0, over)
    best = max((LG._D(_h(b)) for b in elig), default=None)
    return {"rule": rule, "stop_px": float(stop), "legs": [_served(x) for x in legs],
            "pct": pct, "r": (pct / SFR.SF_STOP_PCT if pct is not None else None),
            "metric": metric, "metric_t": metric_t,
            "best_pct": (float((best - fill) / fill * 100) if best is not None else None),
            "through_t": (LG._iso_t(_t(elig[-1])) if elig else None), "final": final}


def _target(fill: Decimal, risk: Decimal, mult) -> Decimal:
    """The partial's price — the SAME arithmetic LG._walk makes (fill + mult × risk)."""
    return fill + LG._D(mult) * risk


def _leg(why: str, t, px: Decimal, frac: Fraction) -> dict:
    return {"why": why, "t": LG._iso_t(t), "px": px, "frac": Fraction(frac)}


def _served(leg: dict) -> dict:
    return {"why": leg["why"], "t": leg["t"], "px": float(leg["px"]), "frac": float(leg["frac"])}


def _pct(legs: list, fill: Decimal) -> float:
    """Σ frac × (px / entry − 1) × 100 — gross, exact until the last step."""
    tot = sum((Fraction(leg["frac"]) * (Fraction(leg["px"]) / Fraction(fill) - 1) for leg in legs), Fraction(0))
    return float(tot * 100)


def _metric(fill: Decimal, reg: list, t0: datetime, over: bool) -> tuple:
    """(R8) ONE LG._walk to the regular close: +SF_WIN_UP_PCT before −SF_WIN_DOWN_PCT. "win" / "loss" / "open" (the
    session still printing) / "flat" (the session over, neither hit). No minutes → ("open", None), no _walk call."""
    elig = [b for b in reg if LG._aware(_t(b)) >= t0]
    if not elig:
        return ("flat" if over else "open"), None
    stop = fill * (1 - LG._D(SFR.SF_WIN_DOWN_PCT) / 100)
    res = LG._walk({}, elig, 0, fill, fill - stop, SFR.SF_WIN_UP_PCT / SFR.SF_WIN_DOWN_PCT, stop, not over)
    return res.get("outcome"), res.get("exit_t")


def walks(entry_px, entry_t, bars1, session) -> dict:
    """{rule: walk(...)} for EVERY rule in SF_EXIT_RULES — one minute list, nothing loaded."""
    return {rule: walk(entry_px, entry_t, bars1, session, rule) for rule in SFR.SF_EXIT_RULES}


def net_pct(legs: list, entry_px: float, *, bps: float, slip_usd: float) -> Optional[float]:
    """Study only: Σ frac × the house net % (divergence.net_pct's formula: (x(1 − c_x) − e(1 + c_e)) / e × 100,
    c_p = bps + slip_usd / p). None on no legs or a bad entry."""
    try:
        e = float(entry_px)
    except (TypeError, ValueError):
        return None
    if not legs or not e > 0:
        return None

    def cside(p: float) -> float:
        return bps + slip_usd / p

    tot = 0.0
    for leg in legs:
        x = float(leg["px"])
        tot += float(leg["frac"]) * (x * (1 - cside(x)) - e * (1 + cside(e))) / e * 100
    return tot
