"""Research context — outcomes per signal (spec 2026-12-24 §3.4; WP-5). A SEPARATE module and a SEPARATE file.

RESEARCH ONLY. PURE: no I/O. No feature module may import this one (an AST test pins it): outcomes may read snapshots,
never the reverse. During HOLDOUT the outcomes file may fill, but nothing summarises it until the read date.

Horizons (HIS CALL #4, accepted 2026-12-24 as research hypotheses, still UNMEASURED): `C.HORIZONS_MIN` minutes and the
actual regular close; for Luk also the closes of D+`C.LUK_HORIZON_SESSIONS`.

  * Measured from the first whole minute at or after `P`, against the TRIGGER, on 1-minute bars `(t_start, o, h, l, c,
    v)`. A bar counts when it lies wholly inside the window (start ≥ t0, start + 1 min ≤ t1) — the same rule as
    EQ:`trading/pounce/journal.excursions` (parity test once EQ lands).
  * `mfe_r` ≥ 0, `mae_r` ≤ 0, `close_r` signed. A short's MAE uses the HIGHS, its MFE the lows.
  * The regular close (13:00 ET on a half day) caps every window; a capped window sets `truncated: true`.
  * `stop`: the first minute that touches the stop. A stop and a favourable extreme in the same minute → stop first
    (`gajjala/ledger.py _walk`): `mfe_before_stop_r` never counts the stop minute.
  * `first_failed_followthrough`: the first CLOSED 5-minute bar (clock-aligned, wholly after t0, before the close)
    that closes back through the trigger: time, minutes since t0, volume ÷ the break bar's volume.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional, Sequence

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS

ONE_MIN = timedelta(minutes=1)
OUTCOME_DEF = f"outcome@{C.RC_VERSION}"


def _num(x: Any) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ceil_minute(t: datetime) -> datetime:
    base = t.replace(second=0, microsecond=0)
    return base if base == t else base + ONE_MIN


def _bars(bars_1m) -> list:
    out = {}
    for b in bars_1m or []:
        if not isinstance(b, (tuple, list)) or len(b) < 6:
            raise ValueError("a 1-minute bar is (t_start, open, high, low, close, volume)")
        t = SS.parse_ts(b[0])
        if t is None:
            continue
        vals = tuple(_num(x) for x in b[1:6])
        if any(v is None for v in vals[:4]):
            continue
        out[t] = (t,) + vals
    return [out[k] for k in sorted(out)]


def _risk(side, trig, stop):
    if trig is None or stop is None or trig <= 0 or stop <= 0:
        return None, "invalid_stop"
    r = (trig - stop) if side == "long" else (stop - trig)
    if r == 0:
        return None, "zero_risk"
    if r < 0:
        return None, "invalid_stop"
    return r, None


def _window(bars, side, trig, risk, t0, t1) -> dict:
    sel = [b for b in bars if b[0] >= t0 and b[0] + ONE_MIN <= t1]
    out = {"bars_n": len(sel), "mfe_r": None, "mae_r": None, "close_r": None}
    if not sel or risk is None:
        return out
    hi, lo, last = max(b[2] for b in sel), min(b[3] for b in sel), sel[-1][4]
    fav, adv, cl = (hi - trig, lo - trig, last - trig) if side == "long" else (trig - lo, trig - hi, trig - last)
    out.update(mfe_r=max(0.0, fav) / risk, mae_r=min(0.0, adv) / risk, close_r=cl / risk)
    return out


def _stop(bars, side, trig, stop, risk, t0, t1) -> dict:
    """The first stop minute inside [t0, close) and the favourable excursion strictly before it."""
    sel = [b for b in bars if b[0] >= t0 and b[0] + ONE_MIN <= t1]
    best = 0.0
    for i, b in enumerate(sel):
        hit = (b[3] <= stop) if side == "long" else (b[2] >= stop)
        if hit:
            return {"hit": True, "t": b[0], "minutes_from_t0": (b[0] - t0).total_seconds() / 60.0,
                    "mfe_before_stop_r": (best / risk) if risk else None}
        fav = (b[2] - trig) if side == "long" else (trig - b[3])
        best = max(best, fav)
    return {"hit": False, "t": None, "minutes_from_t0": None,
            "mfe_before_stop_r": (best / risk) if (risk and sel) else None}


def _five(bars, t0, t_close) -> list:
    """Clock-aligned 5-minute bars built from 1-minute bars, wholly inside [t0, t_close): (start, close, volume)."""
    k = C.FAILED_FT_BAR_MIN
    buckets: Dict[datetime, list] = {}
    for b in bars:
        et = b[0].astimezone(SS.ET)
        start = b[0] - timedelta(minutes=et.minute % k, seconds=et.second, microseconds=et.microsecond)
        buckets.setdefault(start, []).append(b)
    out = []
    for start in sorted(buckets):
        end = start + timedelta(minutes=k)
        if start < t0 or end > t_close:
            continue
        rows = buckets[start]
        vol = sum(b[5] for b in rows if b[5] is not None) if any(b[5] is not None for b in rows) else None
        out.append((start, end, rows[-1][4], vol))
    return out


def read(alert: dict, bars_1m: Sequence, horizons: Sequence, closes: Optional[dict] = None, *,
         splits: Optional[dict] = None, closes_cached_on: Any = None) -> dict:
    """One outcome row for one signal. `alert` = `snapshot.signal_of(...)` (event_id, side, trigger, stop, D,
    published_t, optional `entry_bar_volume`); `horizons` = minutes and/or `C.HORIZON_CLOSE`; `closes` = {session
    date: close} for the Luk D+k closes (None for Gajjala). Never a verdict, never a summary.

    §2.2 #6: the D+k closes come from a daily frame that a split after `D` may have re-adjusted, while the trigger is
    as printed on `D`. `splits` (the `sources.split_check` shape) is checked over (`D`, the later of D+k and
    `closes_cached_on`]: a split there → that close_r is null, `split_suspect`; a list not read or not covering the
    span → the value is kept with `split: "unchecked"` (left out of a test). The 1-minute horizons are as printed on
    `D` and need no split check."""
    side = alert.get("side")
    if side not in ("long", "short"):
        raise ValueError(f"unknown side {side!r}")
    D = SS.check_covered(SS.as_day(alert.get("D")))
    P = SS.parse_ts(alert.get("published_t"))
    if P is None:
        raise ValueError("an outcome needs the publication moment P")
    trig, stop = _num(alert.get("trigger")), _num(alert.get("stop"))
    risk, rreason = _risk(side, trig, stop)
    bars = _bars(bars_1m)
    t0 = _ceil_minute(P)
    t_close = SS.close_et(D).astimezone(t0.tzinfo)
    last_t = bars[-1][0] + ONE_MIN if bars else None

    hz = {}
    for h in horizons:
        if h == C.HORIZON_CLOSE:
            t1, trunc, key = t_close, False, C.HORIZON_CLOSE
        else:
            if isinstance(h, bool) or not isinstance(h, int) or h <= 0:
                raise ValueError(f"a horizon is a positive minute count or {C.HORIZON_CLOSE!r}, not {h!r}")
            want = t0 + timedelta(minutes=h)
            t1, trunc, key = min(want, t_close), want > t_close, str(h)
        w = _window(bars, side, trig, risk, t0, t1) if t1 > t0 else {"bars_n": 0, "mfe_r": None, "mae_r": None,
                                                                     "close_r": None}
        w["t0"], w["t1"], w["truncated"] = t0, t1, trunc
        w["complete"] = bool(not trunc and w["bars_n"] > 0 and last_t is not None and last_t >= t1)
        w["reason"] = None if w["mfe_r"] is not None else (rreason or ("minutes_not_cached" if w["bars_n"] == 0
                                                                       else None))
        hz[key] = w

    sess = {}
    if closes is not None:
        from catalysts.medical.reaction import add_market_days
        cmap = {SS.as_day(k): _num(v) for k, v in closes.items()}
        from research_context.market import SPLIT_SUSPECT
        from research_context.sources import split_check
        cached = None
        if closes_cached_on is not None:
            m = SS.parse_ts(closes_cached_on)
            cached = m.astimezone(SS.ET).date() if m is not None else SS.as_day(closes_cached_on)
        for k in C.LUK_HORIZON_SESSIONS:
            d = add_market_days(D, k)
            c = cmap.get(d)
            sp = split_check(splits, D, max(d, cached) if cached is not None else d)
            if risk is None:
                sess[str(k)] = {"date": d, "close_r": None, "reason": rreason, "split": sp["split"]}
            elif c is None:
                sess[str(k)] = {"date": d, "close_r": None, "reason": "missing_end", "split": sp["split"]}
            elif sp["split"] == SPLIT_SUSPECT:
                sess[str(k)] = {"date": d, "close_r": None, "reason": "split_suspect", "split": sp["split"],
                                "split_events": sp["events"]}
            else:
                sess[str(k)] = {"date": d, "close_r": ((c - trig) if side == "long" else (trig - c)) / risk,
                                "reason": None, "split": sp["split"]}

    st = _stop(bars, side, trig, stop, risk, t0, t_close) if risk is not None else \
        {"hit": None, "t": None, "minutes_from_t0": None, "mfe_before_stop_r": None, "reason": rreason}

    ff = {"t": None, "minutes_from_t0": None, "vol_over_break": None, "reason": None}
    if trig is None:
        ff["reason"] = "invalid_stop"
    else:
        brk = _num(alert.get("entry_bar_volume"))
        for start, end, cl, vol in _five(bars, t0, t_close):
            back = (cl < trig) if side == "long" else (cl > trig)
            if back:
                ff.update(t=end, minutes_from_t0=(end - t0).total_seconds() / 60.0,
                          vol_over_break=(vol / brk) if (vol is not None and brk) else None)
                break

    row = {
        "_id": f"{C.RC_VERSION}|{alert['event_id']}|outcome",
        "rc_version": C.RC_VERSION, "def": OUTCOME_DEF, "event_id": alert["event_id"],
        "strategy": alert.get("strategy"), "side": side, "D": D, "t0": t0, "risk_ps": risk,
        "risk_reason": rreason, "horizons": hz, "sessions": sess, "stop": st,
        "first_failed_followthrough": ff,
    }
    return S.check_row(S.clean(row))


__all__ = ["read", "OUTCOME_DEF"]
