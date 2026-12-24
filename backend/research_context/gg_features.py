"""Gajjala measurements, frozen at the signal (spec 2026-12-24 §2.5, WP-3). RESEARCH ONLY — UNMEASURED.

ONE pure reader over the detector's own output, `(Frame, Read)`. It uses the read's own `leg`, `base`, `entry_bar_t`
and `frame`; it never detects again inside `read`, never parses a criterion's text, never fetches, writes or reads a
clock. Nothing in the app imports it; nothing here is a gate, a filter, a score or a second A+.

Time rules (§2.2):
  * `T` = the close of the signal's entry bar (a moment: aware datetime / ISO with offset / epoch; a NAIVE value is UTC,
    the `sessions.parse_ts` convention). The frame's stamps are naive ET bar-CLOSE stamps (bars.py); they are read as
    ET, never UTC (`chart_maps/gajjala/latency.py` clock rule).
  * Only bars whose close stamp is at or before `T` are read: the frame is cut at `T` first, so a bar printed later can
    never move a value. `prior_days` bars dated on or after the signal's session are refused (counted, never used).

Reproduction check (§2.5): the read handed in must be the detector re-run on bars cut at `T` (`rebuild` does that with
the app's own `detectors.read_all`). Its setup, entry bar, trigger and stop must EQUAL the alert row's (and its frame,
when the row stores one), and `T` must be its entry bar's close; else every bar-built `gg.*` field is null,
`read_not_reproduced`. No alert row given = nothing proven = `read_not_reproduced` (fail closed). `gajjala_reads` is
overwritten every pass, so it is never the source.

`gg.ema_hold` may be COPIED from the claim's `gg_like` stamp: only the check whose key is `ema_hold`
(`chart_maps/gajjala/gg_like.py:299`); that module's verdict / failed / unknown are never read [fixed: C28].

`gg.vwap_at_break` is tagged `outside_gg_rules` (his chart is 9 EMA, 21 EMA, price, volume).
"""
from __future__ import annotations

import copy
import math
import statistics
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS

ET = SS.ET
STAMP_FMT = "%Y-%m-%d %H:%M"                    # = bars.Frame.t (the bar's CLOSE, naive ET)

F_VOL_RUN = "gg.vol_run_over_pullback"
F_VOL_DOWN_UP = "gg.vol_down_over_up"
F_WIDTH_PCT = "gg.base_width_pct"
F_WIDTH_R = "gg.base_width_r"
F_CLOSE_LOC = "gg.break_close_loc"
F_BREAK_VOL = "gg.break_vol_over_base_median"
F_RVOL = "gg.rvol_same_clock"
F_EMA_HOLD = "gg.ema_hold"
F_VWAP = "gg.vwap_at_break"
F_K_RULES = "gg.k_rules"
BAR_FIELDS = (F_VOL_RUN, F_VOL_DOWN_UP, F_WIDTH_PCT, F_WIDTH_R, F_CLOSE_LOC, F_BREAK_VOL, F_RVOL, F_VWAP, F_K_RULES)
FIELDS = BAR_FIELDS[:7] + (F_EMA_HOLD,) + BAR_FIELDS[7:] + tuple(C.SUBJECTIVE_FIELDS_GG)

SRC_FRAME = "chart_maps.gajjala bars.Frame cut at T + the rebuilt detector read"
SRC_PRIOR = "prior sessions' bars.Frame of the same timeframe"
SRC_STAMP = "gajjala_alerts.gg_like.checks[key=ema_hold]"
SRC_VWAP = "chart_maps.gajjala_watch.vwap minute_vwap + frame_values"
SRC_RULES = "chart_maps.gajjala.detectors read criteria (rebuilt at T)"
SRC_SUBJECTIVE = "his eye (GG) — not measured"
TAG_OUTSIDE = "outside_gg_rules"
EMA_HOLD_KEY = "ema_hold"                        # the ONE gg_like check key this module reads


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x: Any) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    f = float(x)
    return f if math.isfinite(f) else None


def _et(stamp: Any) -> Optional[datetime]:
    """A naive ET bar stamp 'YYYY-MM-DD HH:MM' → aware ET datetime; None when unreadable."""
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.strptime(stamp.strip()[:16], STAMP_FMT).replace(tzinfo=ET)
    except ValueError:
        return None


def _moment(T: Any) -> datetime:
    t = SS.parse_ts(T)
    if t is None:
        raise ValueError(f"T must be a moment (the entry bar's close), not {T!r}")
    return t


def _f(name: str, value: Any, *, kind: str = "measured", source: str = SRC_FRAME, as_of: Any = None,
       inputs: Optional[dict] = None, reason: Optional[str] = None) -> dict:
    return S.field(name, value, kind=kind, source=source, as_of=as_of, inputs=inputs, reason=reason)


def _null(name: str, reason: str, *, kind: str = "measured", source: str = SRC_FRAME, as_of: Any = None,
          inputs: Optional[dict] = None) -> dict:
    return _f(name, None, kind=kind, source=source, as_of=as_of, inputs=inputs, reason=reason)


def _pick_frame(frame: Any, tf: Any):
    """(Frame | None, raw 1-minute frame | None). A `bars.Frames` gives the frame of the read's own timeframe and its
    raw minutes; a bare `Frame` is used only when its timeframe IS the read's (a 15-minute Fade never reads 5m bars)."""
    by = getattr(frame, "by", None)
    if isinstance(by, dict):
        F = by.get(tf)
        return F, getattr(frame, "raw", None)
    if frame is not None and getattr(frame, "frame", None) == tf and hasattr(frame, "t"):
        return frame, None
    return None, None


def cut(F, T: Any):
    """The frame as it stood at `T`: only bars whose CLOSE stamp is at or before `T` (lists truncated, `today`
    clipped, `df` truncated, `minutes` of the kept buckets only). EMAs are causal, so a cut changes no kept value.
    Pure: the input frame is never touched."""
    from chart_maps.gajjala.bars import Frame
    t = _moment(T)
    n = 0
    for s in F.t:
        e = _et(s)
        if e is None or e > t:
            break
        n += 1
    df = getattr(F, "df", None)
    df = df.iloc[:n].copy() if df is not None and len(df) == len(F.t) else None   # a ragged df is never carried
    G = Frame(o=list(F.o[:n]), h=list(F.h[:n]), l=list(F.l[:n]), c=list(F.c[:n]), v=list(F.v[:n]),
              t=list(F.t[:n]), session=list(F.session[:n]), ema9=list(F.ema9[:n]), ema21=list(F.ema21[:n]),
              today=range(min(F.today.start, n), min(max(F.today.start, F.today.stop), n)),
              df=df, frame=F.frame)
    keep = set(G.t)
    G.minutes = {k: list(v) for k, v in (getattr(F, "minutes", None) or {}).items() if k in keep}
    return G


def rebuild(frames: Dict[str, Any], setup: str, T: Any, ctx: Optional[dict] = None, *, primary: str = "5m",
            slow: str = "15m") -> Optional[dict]:
    """The detector re-run on bars cut at `T` — the app's own `detectors.read_all`, never a copy — and the read of
    `setup`. `frames` = {tf: Frame}; `ctx` as read_all takes it (symbol, float_read, session_volume). None for an
    unknown setup. Pure: the frames handed in are never touched."""
    from chart_maps.gajjala import detectors as D
    cut_frames = {tf: (cut(F, T) if F is not None else None) for tf, F in (frames or {}).items()}
    out = D.read_all(cut_frames, ctx, primary=primary, slow=slow)
    r = out.get(setup)
    return copy.deepcopy(r) if isinstance(r, dict) else None


# ── reproduction check ────────────────────────────────────────────────────────────────────────────────────────────
def reproduction(read: Any, alert: Any, T: Any) -> Tuple[bool, str]:
    """(True, "") when the rebuilt read equals the alert row on setup, entry bar, trigger, stop (and frame, when the
    row stores one) and `T` is that entry bar's close; else (False, why). Exact equality: the alert stores the read's
    own floats (alerts.py run_pass `base`), so a reproduced read carries the same bytes."""
    t = _moment(T)
    if not isinstance(alert, dict):
        return False, "no_alert_row"
    if not isinstance(read, dict):
        return False, "no_read"
    if read.get("broke") is not True or not isinstance(read.get("entry_bar_t"), str):
        return False, "read_not_broke"
    for k in ("setup", "entry_bar_t"):
        if read.get(k) != alert.get(k):
            return False, f"{k}_differs"
    for k in ("trigger", "stop"):
        a, b = _num(read.get(k)), _num(alert.get(k))
        if a is None or b is None or a != b:
            return False, f"{k}_differs"
    if alert.get("frame") is not None and alert.get("frame") != read.get("frame"):
        return False, "frame_differs"
    e = _et(read["entry_bar_t"])
    if e is None or e != t:
        return False, "T_not_entry_close"
    a = _et(read.get("as_of_bar_t"))
    if a is None or a > t:
        return False, "read_as_of_after_T"
    return True, ""


# ── spans on the frame ────────────────────────────────────────────────────────────────────────────────────────────
def _idx(F, stamp: Any) -> Optional[int]:
    try:
        return list(F.t).index(stamp)
    except ValueError:
        return None


def _run_idx(F, read: dict, j: int):
    """The run-up bars: the leg's `bars` bars ending at `e_t` (the 🎾 leg's `s_t` is the drop bar, its run starts one
    bar later — detectors.reversal_squeeze `R`). → list of indices, or a null reason."""
    leg = read.get("leg")
    if not isinstance(leg, dict):
        return "missing_anchor"
    e = _idx(F, leg.get("e_t"))
    n = leg.get("bars")
    if e is None or isinstance(n, bool) or not isinstance(n, int) or n < 1 or e >= j:
        return "missing_anchor"
    s = e - n + 1
    s_t = _et(leg.get("s_t"))
    if s < 0 or s_t is None or _et(F.t[s]) is None or s_t > _et(F.t[s]):
        return "missing_anchor"
    return list(range(s, e + 1))


def _base_idx(F, read: dict, j: int):
    """The base / pullback bars from the read's own `base` span; null reason when there is none or it is off the
    frame / not before the entry bar."""
    base = read.get("base")
    if not isinstance(base, dict):
        return "no_closed_base"
    a, b = _idx(F, base.get("from_t")), _idx(F, base.get("to_t"))
    n = base.get("bars")
    if a is None or b is None or b < a or b >= j or (isinstance(n, int) and not isinstance(n, bool)
                                                     and n != b - a + 1):
        return "missing_anchor"
    return list(range(a, b + 1))


def _bars_ok(F, idx: Iterable[int], cols=("o", "h", "l", "c", "v")) -> bool:
    return all(_num(getattr(F, c)[i]) is not None for i in idx for c in cols)


def _mean(xs: List[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


# ── the measured fields ───────────────────────────────────────────────────────────────────────────────────────────
def _vol_run_over_pullback(F, run, base, as_of) -> dict:
    if isinstance(base, str):
        return _null(F_VOL_RUN, base, as_of=as_of)
    if isinstance(run, str):
        return _null(F_VOL_RUN, run, as_of=as_of)
    rv, bv = [F.v[i] for i in run], [F.v[i] for i in base]
    m_run, m_base = _mean(rv), _mean(bv)
    inp = {"run_bars": len(rv), "base_bars": len(bv), "run_mean_vol": m_run, "base_mean_vol": m_base,
           "run_from_t": F.t[run[0]], "base_from_t": F.t[base[0]], "base_to_t": F.t[base[-1]]}
    if not m_base:
        return _null(F_VOL_RUN, "zero_volume", as_of=as_of, inputs=inp)
    return _f(F_VOL_RUN, m_run / m_base, as_of=as_of, inputs=inp)


def _vol_down_over_up(F, base, as_of) -> dict:
    if isinstance(base, str):
        return _null(F_VOL_DOWN_UP, base, as_of=as_of)
    red = [F.v[i] for i in base if F.c[i] < F.o[i]]
    green = [F.v[i] for i in base if F.c[i] > F.o[i]]
    m_red, m_green = _mean(red), _mean(green)
    inp = {"n_red": len(red), "n_green": len(green), "n_flat": len(base) - len(red) - len(green),
           "red_mean_vol": m_red, "green_mean_vol": m_green}
    if not red:                                  # a mean over no red bar does not exist — unknown, never 0
        return _null(F_VOL_DOWN_UP, "zero_volume", as_of=as_of, inputs=dict(inp, why="no_red_bars"))
    if not green:
        return _null(F_VOL_DOWN_UP, "zero_volume", as_of=as_of, inputs=dict(inp, why="no_green_bars"))
    if not m_green:
        return _null(F_VOL_DOWN_UP, "zero_volume", as_of=as_of, inputs=dict(inp, why="green_volume_zero"))
    return _f(F_VOL_DOWN_UP, m_red / m_green, as_of=as_of, inputs=inp)


def _risk(read: dict) -> Tuple[Optional[float], Optional[str]]:
    trg, stp = _num(read.get("trigger")), _num(read.get("stop"))
    if trg is None or stp is None:
        return None, "invalid_stop"
    r = trg - stp                                # Gajjala setups are long: risk = trigger − stop
    if r == 0:
        return None, "zero_risk"
    if r < 0:
        return None, "invalid_stop"
    return r, None


def _base_width(F, read, base, as_of) -> Tuple[dict, dict]:
    if isinstance(base, str):
        return _null(F_WIDTH_PCT, base, as_of=as_of), _null(F_WIDTH_R, base, as_of=as_of)
    hi, lo = max(F.h[i] for i in base), min(F.l[i] for i in base)
    width = hi - lo
    inp = {"base_high": hi, "base_low": lo, "base_bars": len(base)}
    pct = (_null(F_WIDTH_PCT, "zero_range", as_of=as_of, inputs=inp) if hi <= 0
           else _f(F_WIDTH_PCT, width / hi * 100, as_of=as_of, inputs=dict(inp, unit="pct of base high")))
    risk, why = _risk(read)
    rin = dict(inp, trigger=_num(read.get("trigger")), stop=_num(read.get("stop")), risk_ps=risk)
    r = (_null(F_WIDTH_R, why, as_of=as_of, inputs=rin) if why
         else _f(F_WIDTH_R, width / risk, as_of=as_of, inputs=rin))
    return pct, r


def _break_close_loc(F, j, as_of) -> dict:
    h, lo, c = F.h[j], F.l[j], F.c[j]
    inp = {"bar_t": F.t[j], "high": h, "low": lo, "close": c}
    if h == lo:
        return _null(F_CLOSE_LOC, "zero_range", as_of=as_of, inputs=inp)
    return _f(F_CLOSE_LOC, (c - lo) / (h - lo), as_of=as_of, inputs=inp)


def _break_vol_over_base_median(F, j, base, as_of) -> dict:
    if isinstance(base, str):
        return _null(F_BREAK_VOL, base, as_of=as_of)
    med = statistics.median([F.v[i] for i in base])
    inp = {"break_vol": F.v[j], "base_median_vol": med, "n": len(base)}
    if not med:
        return _null(F_BREAK_VOL, "zero_median", as_of=as_of, inputs=inp)
    return _f(F_BREAK_VOL, F.v[j] / med, as_of=as_of, inputs=inp)


def _window_days(D: date) -> List[date]:
    """The RVOL_SAME_CLOCK_SESSIONS sessions before `D`, oldest first (the app's calendar via `sessions`)."""
    anchor, end = SS.window(D, C.RVOL_SAME_CLOCK_SESSIONS)
    out, d = [], anchor + timedelta(days=1)
    while d <= end:
        if SS.is_session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def _after_early_close(day: date, clock_start: datetime) -> bool:
    """The bar (by its START clock) sits at or after `day`'s early close — a half day only."""
    if not SS.is_half_day(day):
        return False
    close = SS.close_et(day)
    start = datetime.combine(day, clock_start.timetz().replace(tzinfo=None), tzinfo=ET)
    return start >= close


def _prior_frames(prior_days: Any) -> list:
    if prior_days is None:
        return []
    if isinstance(prior_days, dict):
        return list(prior_days.values())
    return list(prior_days)


def _rvol_same_clock(F, j, prior_days, D: date, tf: str, as_of) -> dict:
    """Break bar volume ÷ median volume of the SAME clock bar over the prior RVOL_SAME_CLOCK_SESSIONS sessions
    (MINE, §6 #11). Null: fewer than RVOL_SAME_CLOCK_MIN_SESSIONS found (`short_history`), median 0 (`zero_median`),
    or the clock bar falls after an early close on the signal's day or any window day (`half_day`). Never infinity."""
    from chart_maps.gajjala.bars import RULE_OF
    import pandas as pd
    bar_close = _et(F.t[j])
    clock = F.t[j][11:16]
    start = bar_close - pd.Timedelta(RULE_OF[tf]).to_pytimedelta()
    days = _window_days(D)
    vols: Dict[date, float] = {}
    refused = mismatched = duplicates = 0
    for G in _prior_frames(prior_days):
        G = getattr(G, "by", {}).get(tf) if isinstance(getattr(G, "by", None), dict) else G
        if G is None or getattr(G, "frame", None) != tf:
            mismatched += 1
            continue
        for i in getattr(G, "today", range(0)):
            if not (0 <= i < len(G.t)):
                continue
            e = _et(G.t[i])
            if e is None or G.t[i][11:16] != clock:
                continue
            d = e.date()
            if d >= D:
                refused += 1                    # look-ahead: a bar of the signal's day or later is never a baseline
                continue
            v = _num(G.v[i])
            if v is None or d not in days:
                continue
            if d in vols:
                duplicates += 1
                continue
            vols[d] = v
    half = sorted(d.isoformat() for d in [D] + days if _after_early_close(d, start))
    found = [vols[d] for d in days if d in vols]
    inp = {"clock": clock, "frame": tf, "break_vol": F.v[j], "sessions_window": len(days),
           "sessions_found": len(found), "zero_count": sum(1 for v in found if v == 0),
           "window_from": days[0].isoformat() if days else None, "window_to": days[-1].isoformat() if days else None,
           "refused_on_or_after_D": refused, "frame_mismatch": mismatched, "duplicate_days": duplicates,
           "half_day_sessions": half}
    if half:
        return _null(F_RVOL, "half_day", source=SRC_PRIOR, as_of=as_of, inputs=inp)
    if len(found) < C.RVOL_SAME_CLOCK_MIN_SESSIONS:
        return _null(F_RVOL, "short_history", source=SRC_PRIOR, as_of=as_of, inputs=inp)
    med = statistics.median(found)
    inp["median_vol"] = med
    if not med:
        return _null(F_RVOL, "zero_median", source=SRC_PRIOR, as_of=as_of, inputs=inp)
    return _f(F_RVOL, F.v[j] / med, source=SRC_PRIOR, as_of=as_of, inputs=inp)


def _ema_attr(setup: str) -> Optional[str]:
    """The Frame attribute of the setup's EMA (gg_like.EMA_HOLD → bars.EMA_TONES), never a typed period."""
    from chart_maps.gajjala import gg_like as GL
    which = GL.EMA_HOLD.get(setup)
    return GL._ema_tone(which)[0] if which else None


def _ema_hold_copied(alert: Any, T: datetime) -> Optional[dict]:
    """The claim's frozen `gg_like` check `ema_hold`, judged at the alert's own entry bar, at or before `T`. Reads the
    block's `entry_bar_t` / `as_of` / `checks` and, inside `checks`, only each item's `key` until the `ema_hold` one.
    None when absent or not readable (the caller derives it instead)."""
    if not isinstance(alert, dict):
        return None
    blk = alert.get("gg_like")
    if not isinstance(blk, dict) or blk.get("entry_bar_t") != alert.get("entry_bar_t"):
        return None
    as_of = blk.get("as_of")
    a = _et(as_of)
    if a is None or a > T:
        return None
    checks = blk.get("checks")
    if not isinstance(checks, list):
        return None
    ch = next((x for x in checks if isinstance(x, dict) and x.get("key") == EMA_HOLD_KEY), None)
    if ch is None or ch.get("ok") is None:
        return None
    under, n = ch.get("value"), ch.get("bars")
    if (isinstance(under, bool) or not isinstance(under, int) or isinstance(n, bool) or not isinstance(n, int)
            or n < 1 or not 0 <= under <= n):
        return None
    return _f(F_EMA_HOLD, n - under, kind="copied", source=SRC_STAMP, as_of=as_of,
              inputs={"of": n, "under": under, "ema": ch.get("need"), "rule": "close on or above the EMA"})


def _ema_hold_derived(F, read, base, as_of) -> dict:
    kw = {"kind": "derived", "as_of": as_of}
    if isinstance(base, str):
        return _null(F_EMA_HOLD, base, **kw)
    attr = _ema_attr(read.get("setup"))
    if attr is None:
        return _null(F_EMA_HOLD, "missing_anchor", **kw)
    ema = getattr(F, attr)
    vals = [_num(ema[i]) for i in base]
    if any(v is None for v in vals):
        return _null(F_EMA_HOLD, "ema_warmup", inputs={"ema": attr, "of": len(base)}, **kw)
    under = sum(1 for i, e in zip(base, vals) if F.c[i] < e)          # = gg_like._c_ema_hold: on or above holds
    return _f(F_EMA_HOLD, len(base) - under, inputs={"of": len(base), "under": under, "ema": attr,
                                                     "rule": "close on or above the EMA"}, **kw)


def _vwap_at_break(F, j, raw, D: date, tf: str, T: datetime, as_of) -> dict:
    from chart_maps.gajjala.bars import RULE_OF
    from chart_maps.gajjala_watch import vwap as VW
    import pandas as pd
    kw = {"kind": "derived", "source": SRC_VWAP, "as_of": as_of}
    inp = {"tag": TAG_OUTSIDE}
    if raw is None or len(raw) == 0:
        return _null(F_VWAP, "minutes_not_cached", inputs=inp, **kw)
    sess = VW.sessions()
    if sess is None:
        return _null(F_VWAP, "engine_not_landed", inputs=dict(inp, why="vwap_sessions_off"), **kw)
    idx = raw.index
    if getattr(idx, "tz", None) is not None:
        raw = raw.set_axis(idx.tz_convert("UTC").tz_localize(None))
    t_utc = pd.Timestamp(T).tz_convert("UTC").tz_localize(None)
    raw = raw[raw.index + pd.Timedelta(minutes=1) <= t_utc]           # 1-minute rows CLOSED by T (index = bar start)
    close_utc = pd.Timestamp(SS.close_et(D)).tz_convert("UTC").tz_localize(None)
    vw = VW.minute_vwap(raw, D.isoformat(), sessions=sess, rth_close=close_utc)
    label = pd.Timestamp(_et(F.t[j])).tz_convert("UTC").tz_localize(None)
    val = VW.frame_values(vw, [label], RULE_OF[tf])[0] if vw is not None else None
    inp.update({"sessions": list(sess), "bar_t": F.t[j], "close": F.c[j]})
    if val is None or not val:
        return _null(F_VWAP, "minutes_not_cached", inputs=inp, **kw)
    return _f(F_VWAP, {"vwap": val, "distance_pct": (F.c[j] - val) / val * 100}, inputs=inp, **kw)


def _subjective() -> Dict[str, dict]:
    return {n: S.field(n, None, kind="subjective", source=SRC_SUBJECTIVE, as_of=None)
            for n in C.SUBJECTIVE_FIELDS_GG}


# ── the reader ────────────────────────────────────────────────────────────────────────────────────────────────────
def read(frame: Any, read: Any, prior_days: Any, T: Any, *, alert: Optional[dict] = None) -> Dict[str, dict]:
    """{field: rc1 object} for one Gajjala signal (§2.5).

    `frame` = the read's own timeframe: a `bars.Frame`, or a `bars.Frames` (then `by[read.frame]` and its `raw`
    1-minute bars feed the VWAP). `read` = the detector's Read rebuilt on bars cut at `T` (see `rebuild`).
    `prior_days` = the prior sessions' Frames of the same timeframe (a list, or {day: Frame}); each one's `today` bars
    are read. `T` = the entry bar's close. `alert` = the stored alert row (setup, entry_bar_t, trigger, stop, frame,
    gg_like) — required for the reproduction check; none given → every bar-built field is `read_not_reproduced`.

    Never mutates its inputs. Raises only on an unreadable `T` or a session the calendar cannot judge."""
    t = _moment(T)
    as_of = t.isoformat()
    out: Dict[str, dict] = {}
    rd = read if isinstance(read, dict) else {}
    ok, why = reproduction(rd, alert, t)
    copied = _ema_hold_copied(alert, t)

    def all_null(reason: str, extra: Optional[dict] = None) -> Dict[str, dict]:
        res = {}
        for n in BAR_FIELDS:
            kind = "copied" if n == F_K_RULES else "derived" if n == F_VWAP else "measured"
            src = SRC_RULES if n == F_K_RULES else SRC_VWAP if n == F_VWAP else SRC_FRAME
            inp = dict(extra or {})
            if n == F_VWAP:
                inp["tag"] = TAG_OUTSIDE
            res[n] = _null(n, reason, kind=kind, source=src, as_of=as_of, inputs=inp)
        res[F_EMA_HOLD] = copied or _null(F_EMA_HOLD, reason, kind="derived", as_of=as_of, inputs=extra)
        res.update(_subjective())
        return {n: res[n] for n in FIELDS}

    if not ok:
        return all_null("read_not_reproduced", {"why": why})
    tf = rd.get("frame")
    D = SS.check_covered(_et(rd["entry_bar_t"]).date())
    if not SS.is_session(D):
        raise SS.CalendarError(f"{D.isoformat()} is not a session")
    F0, raw = _pick_frame(frame, tf)
    if F0 is None:
        return all_null("no_cached_frame", {"why": "no_frame_of_the_reads_timeframe", "frame": tf})
    F = cut(F0, t)
    j = _idx(F, rd["entry_bar_t"])
    if j is None or j != len(F.t) - 1:
        return all_null("no_cached_frame", {"why": "entry_bar_not_on_frame"})
    run, base = _run_idx(F, rd, j), _base_idx(F, rd, j)
    used = [j] + (run if isinstance(run, list) else []) + (base if isinstance(base, list) else [])
    if not _bars_ok(F, used):
        return all_null("no_cached_frame", {"why": "non_finite_bar"})

    out[F_VOL_RUN] = _vol_run_over_pullback(F, run, base, as_of)
    out[F_VOL_DOWN_UP] = _vol_down_over_up(F, base, as_of)
    out[F_WIDTH_PCT], out[F_WIDTH_R] = _base_width(F, rd, base, as_of)
    out[F_CLOSE_LOC] = _break_close_loc(F, j, as_of)
    out[F_BREAK_VOL] = _break_vol_over_base_median(F, j, base, as_of)
    out[F_RVOL] = _rvol_same_clock(F, j, prior_days, D, tf, as_of)
    out[F_EMA_HOLD] = copied or _ema_hold_derived(F, rd, base, as_of)
    out[F_VWAP] = _vwap_at_break(F, j, raw, D, tf, t, as_of)
    crit = rd.get("criteria")
    out[F_K_RULES] = (_f(F_K_RULES, copy.deepcopy(crit), kind="copied", source=SRC_RULES, as_of=as_of)
                      if isinstance(crit, list) else
                      _null(F_K_RULES, "read_not_reproduced", kind="copied", source=SRC_RULES, as_of=as_of,
                            inputs={"why": "no_criteria"}))
    out.update(_subjective())
    return {n: out[n] for n in FIELDS}


__all__ = ["FIELDS", "BAR_FIELDS", "read", "rebuild", "cut", "reproduction"]
