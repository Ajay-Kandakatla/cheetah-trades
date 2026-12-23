"""🥇 Luk ↓ shorts — his pullback short and parabolic short as PURE functions over closed bars (2026-12-22, spec §3.4).

WHAT. ↘️ Pullback short (-XRflzsd2H0 1:27:13-1:32:55): the name lost its daily 50 EMA within the last
LUK_SHORT_BREAK_LOOKBACK_SESSIONS sessions, the daily 9 EMA is falling and under the 21, today a 5-minute candle rallies
into the prior close's daily 9 EMA, then a LATER 5-minute candle trades under the previous candle's low — the trigger;
the stop is the regular-session high of day. 🎢 Parabolic short (0:08:54-0:17:59, ONE gold trade): at least
LUK_PARABOLIC_ADR_MULT × its daily range above the weekly 9 EMA, a gap up, then a 1-minute close under the open-anchored
VWAP that also trades under the previous 1-minute candle's low.

STATES. The long ones (`detectors.STATES`); every read carries `side: "short"`. A `none` read is never carded. A read
can only be an A+ on the pass that sees its breakdown candle as the latest one (pullback: the latest closed 5-minute
bar; parabolic: a 1-minute bar closed after the previous pass, `detectors.is_fresh_1m`).

STOP. The high of day through the breakdown candle, capped at LUK_STOP_MAX_PCT (exactly at the cap is NOT too wide). No
half-ADR cap, no entry-candle switch, no no-chase test and no minimum risk (HIS CALL #34, #47).

VWAP. `daytrading.indicators.vwap_session` — the house engine, called directly; this module only chooses the rows
(today's raw 1-minute rows) and keys each value by its bar's CLOSE stamp. No formula here.

PURE. Never fetches, never writes, never reads a clock. Every number is read from `chart_maps.luk.constants` at CALL
time. Display only, recorded in shadow by the pass; nothing here sends, trades, sizes or enters a lane. UNMEASURED.
"""
from __future__ import annotations

import logging
import math
from typing import Callable, Optional

import pandas as pd

from chart_maps.gajjala.ledger import _D, plan_of
from chart_maps.luk import bars as LB
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from daytrading.indicators import vwap_session

log = logging.getLogger("chart_maps.luk.shorts")

SETUPS = LC.LUK_SHORT_SETUPS
SRC_HOD = "hod"
SIDE = "short"
NOT_READY = "daily facts not ready"
NO_PLAN_REASON = "no plan — the high-of-day stop sits at or under the trigger"
NO_HOD_REASON = "no regular-session high of day yet"
FACT_EXTRA = ("gap_pct", "touch_ema", "touch_bar_t", "vwap", "ext_w9_adr", "fb9", "was_parabolic")


# ── words (built from the constants at call time) ─────────────────────────────────────────────────────────────────
def _wide_why(risk: float) -> str:
    return f"stop {risk:.1f}% above the trigger — wider than his {LC.LUK_STOP_MAX_PCT:g}% maximum"


def _late_why(minutes) -> str:
    return f"broke down after his first {minutes:g} minutes"


def _over_50_why(trigger, ema) -> str:
    return (f"trigger {DT._px(trigger)} is at or over the daily {LC.LUK_SHORT_BREAK_EMA} EMA {DT._px(ema)} — "
            f"not under the level it lost")


def _window_text(tf: str, minutes) -> str:
    end = DT._open_plus(minutes).strftime("%H:%M")
    return f"his candle window: {DT.FRAME_TEXT[tf]}s to {end} ET (first {minutes:g} minutes)"


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _fast_slow() -> tuple:
    fast, slow = LC.LUK_SHORT_PULLBACK_EMAS
    return f"ema{fast}", f"ema{slow}", f"prev_ema{fast}", f"ema{LC.LUK_SHORT_BREAK_EMA}"


def _finite(x) -> bool:
    if x is None or isinstance(x, bool):
        return False
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _first_rth_1m(F) -> Optional[int]:
    f1 = DT._frame(F, DT.ONE)
    idx = DT._today_rth(f1)
    return idx[0] if idx else None


def _gap_pct(F, prior_close) -> Optional[float]:
    """(the first regular-session 1-minute open ÷ the prior close − 1) × 100 when above 0, else None."""
    k = _first_rth_1m(F)
    if k is None or not _finite(prior_close) or prior_close <= 0:
        return None
    g = (_D(DT._frame(F, DT.ONE).o[k]) / _D(prior_close) - 1) * 100
    return float(g) if g > 0 else None


def _prev_low_level(fr) -> Callable:
    """level(j) = the low of bar j − 1 when j − 1 is a regular-session bar of today, else None (bar j is skipped)."""
    rth = set(DT._today_rth(fr))

    def level(j):
        return fr.l[j - 1] if (j - 1) in rth else None
    return level


def _blank(setup: str, F) -> dict:
    r = DT._blank(setup, F)
    r["side"] = SIDE
    r["hod"] = None
    for k in FACT_EXTRA:
        r["facts"][k] = None
    return r


def _stop_touched_after(F, bt: str, stop) -> bool:
    """A later CLOSED regular-session 1-minute bar (after the breakdown bar's close) printed a high at or over the stop."""
    f1 = DT._frame(F, DT.ONE)
    if f1 is None or stop is None:
        return False
    return any(f1.t[i] > bt and _D(f1.h[i]) >= _D(stop) for i in DT._today_rth(f1))


def _stop_crit(plan: dict) -> dict:
    wide = plan["too_wide"]
    return DT.crit("stop_width", f"stop within {LC.LUK_STOP_MAX_PCT:g}% of the trigger (the high of day)",
                   None if wide is None else not wide,
                   "—" if plan["risk_pct"] is None else (f"{plan['risk_pct']:.1f}% risk"
                                                         + (f" · {plan['why']}" if plan["why"] else "")),
                   f"a stop at most {LC.LUK_STOP_MAX_PCT:g}% over the trigger")


def _apply_plan(r: dict, plan: dict, hod) -> None:
    r.update(stop=plan["stop"], stop_src=plan["stop_src"], risk_pct=plan["risk_pct"], r_usd=plan["r_usd"], hod=hod)


# ── the engines named by the spec ─────────────────────────────────────────────────────────────────────────────────
def short_stop_plan(trigger, hod) -> dict:
    """SH3: stop = the regular-session high of day; R = stop − trigger (`plan_of(stop, trigger)` — ok only when the stop
    sits above the trigger). Too wide when risk > LUK_STOP_MAX_PCT % of the trigger (exactly at the cap is NOT too wide;
    the cap applies while LUK_SHORT_STOP_CAPPED). No minimum risk (HIS CALL #47). `too_wide` None when there is no plan."""
    out = {"stop": None, "stop_src": None, "risk_pct": None, "r_usd": None, "too_wide": None, "why": None}
    if not _finite(trigger) or not _finite(hod) or trigger <= 0:
        return out
    out["stop"], out["stop_src"] = float(hod), SRC_HOD
    plan, r = plan_of(hod, trigger)
    if plan != "ok":
        return out
    t = _D(trigger)
    risk_d = (_D(hod) - t) / t * 100
    out["r_usd"], out["risk_pct"] = r, float(risk_d)
    if LC.LUK_SHORT_STOP_CAPPED and risk_d > _D(LC.LUK_STOP_MAX_PCT):
        out["too_wide"], out["why"] = True, _wide_why(float(risk_d))
    else:
        out["too_wide"] = False
    return out


def first_breakdown_after(frame, start_idx: int, level_fn: Callable, *, window_end_et=None) -> Optional[int]:
    """The first bar j > start_idx of TODAY's regular session with low < level_fn(j) (strict; level_fn → None skips bar
    j) and, when given, a close time ≤ `window_end_et`. The frame holds closed bars only."""
    if frame is None:
        return None
    for j in DT._today_rth(frame):
        if j <= start_idx:
            continue
        if window_end_et is not None and DT._tod(frame.t[j]) > window_end_et:
            break
        lvl = level_fn(j)
        if lvl is not None and _D(frame.l[j]) < _D(lvl):
            return j
    return None


def rth_vwap(F) -> dict:
    """{1-minute bar CLOSE stamp: vwap} for today's regular-session minutes — `daytrading.indicators.vwap_session(rows,
    "rth")` over F.raw's rows of the session date (the engine restarts at the first regular-session minute: his "anchor
    VWAP … from the first one minute candle", 0:16:00). A NaN value is left out."""
    raw = getattr(F, "raw", None)
    if raw is None or not len(raw) or "session" not in raw.columns:
        return {}
    idx = pd.DatetimeIndex(raw.index)
    utc = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    et = utc.tz_convert(LB.ET)
    day = str(getattr(F, "session", "") or "")
    keep = [d.isoformat() == day for d in et.date]
    rows = raw.loc[keep].copy()
    if not len(rows):
        return {}
    rows.index = utc[keep].tz_localize(None)
    vals = vwap_session(rows, DT.RTH)
    out = {}
    step = DT._frame_minutes(DT.ONE)
    for t_et, v in zip(et[keep], vals.tolist()):
        if _finite(v):
            out[DT._shift(t_et.strftime(DT.STAMP_FMT), step)] = float(v)
    return out


# ── the daily tests (step 1 of each detector; `daily_context` reads these alone) ──────────────────────────────────
def _pullback_daily(facts) -> tuple:
    """(ok: True | False | None, criteria, reason) — None = a fact missing (daily facts not ready)."""
    facts = facts or {}
    k9, k21, kp9, k50 = _fast_slow()
    n_max = LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS
    b50 = LC.LUK_SHORT_BREAK_EMA
    fast, slow = LC.LUK_SHORT_PULLBACK_EMAS
    n, e9, e21, p9, e50 = (facts.get("below50_sessions"), facts.get(k9), facts.get(k21), facts.get(kp9),
                           facts.get(k50))
    if not all(_finite(x) for x in (n, e9, e21, p9, e50)):
        return None, [], NOT_READY
    crits = [
        DT.crit("lost_50", f"lost the daily {b50} EMA within the last {n_max} sessions", 1 <= int(n) <= n_max,
                f"{int(n)} closes under the daily {b50} EMA ({DT._px(e50)})",
                f"1 to {n_max} closes under the daily {b50} EMA"),
        DT.crit("ema9_under_21", f"daily {fast} EMA under the {slow}", _D(e9) < _D(e21),
                f"{fast} EMA {DT._px(e9)} vs {slow} EMA {DT._px(e21)}", f"the {fast} EMA under the {slow} EMA"),
        DT.crit("ema9_falling", f"daily {fast} EMA falling", _D(e9) < _D(p9),
                f"{DT._px(e9)} vs {DT._px(p9)} a session earlier", f"the {fast} EMA under its value a session earlier"),
    ]
    bad = next((c for c in crits if c["ok"] is not True), None)
    return (True, crits, "") if bad is None else (False, crits, f"daily test not met — {bad['label']}")


def _parabolic_daily(facts) -> tuple:
    facts = facts or {}
    x = facts.get("ext_w9_adr")
    if not _finite(x):
        return None, [], NOT_READY
    mult, wk = LC.LUK_PARABOLIC_ADR_MULT, LC.LUK_WEEKLY_EMA
    ok = _D(x) >= _D(mult)
    c = DT.crit("extended", f"at least {mult:g}× its daily range above the weekly {wk} EMA (from one gold trade)", ok,
                f"{float(x):.2f}× its daily range above the weekly {wk} EMA",
                f"{mult:g}× or more")
    return (True, [c], "") if ok else (False, [c], f"not extended — {c['label']}")


def daily_context(facts) -> dict:
    """{"pullback_short": bool, "parabolic_short": bool} — step 1 of each detector, facts only (a missing fact → False)."""
    return {"pullback_short": _pullback_daily(facts)[0] is True,
            "parabolic_short": _parabolic_daily(facts)[0] is True}


def _pass_through(r: dict, facts) -> None:
    facts = facts or {}
    r["facts"]["ext_w9_adr"] = facts.get("ext_w9_adr")
    r["facts"]["was_parabolic"] = facts.get("was_parabolic")
    r["facts"]["fb9"] = bool(facts.get("failed_breakout_date"))
    r["facts"]["gap_pct"] = None


# ── ↘️ pullback short ─────────────────────────────────────────────────────────────────────────────────────────────
def pullback_short(F, facts, session_iso, *, prev_through_1m=None) -> dict:
    """SH2 + SH3: the daily context, a rally of a 5-minute high into the prior close's daily 9 EMA, then the first LATER
    5-minute candle under the previous candle's low (C6: the rally candle is never its own breakdown candle). A trigger
    at or over the daily 50 EMA is LISTED (C10, HIS CALL #46); a break after his window is LISTED."""
    setup = "pullback_short"
    tf = LC.LUK_SHORT_TRIGGER_FRAME
    window = LC.LUK_TRIGGER_WINDOW_END_MIN
    r = _blank(setup, F)
    r["facts"]["window_text"] = _window_text(tf, window)
    _pass_through(r, facts)
    facts = facts or {}
    k9, k21, _kp9, k50 = _fast_slow()
    r["facts"]["gap_pct"] = _gap_pct(F, facts.get("close"))
    ok, head, why = _pullback_daily(facts)
    r["criteria"] = list(head)
    if ok is not True:
        r["reason"] = why
        return r
    e9, e21, e50 = facts[k9], facts[k21], facts[k50]
    fast = LC.LUK_SHORT_PULLBACK_EMAS[0]
    fr = DT._frame(F, tf)
    rth = DT._today_rth(fr)
    k = next((i for i in rth if _D(fr.h[i]) >= _D(e9)), None)
    if k is None:
        r["reason"] = f"no rally into the daily {fast} EMA today"
        return r
    head.append(DT.crit("rally", f"rallied into the daily {fast} EMA", True,
                        f"high {DT._px(fr.h[k])} vs daily {fast} EMA {DT._px(e9)}",
                        f"a 5-minute high at or over the daily {fast} EMA ({DT._px(e9)})"))
    r["facts"]["touch_bar_t"] = fr.t[k]
    j = first_breakdown_after(fr, k, _prev_low_level(fr))
    through = fr.t[j] if j is not None else None
    hi = LB.rth_high(F, through)
    slow = LC.LUK_SHORT_PULLBACK_EMAS[1]
    r["facts"]["touch_ema"] = str(slow if hi is not None and _D(hi) >= _D(e21) else fast)
    r["facts"]["frame_text"] = DT.FRAME_TEXT[tf]
    b50 = LC.LUK_SHORT_BREAK_EMA

    def under_50(level):
        return DT.crit("under_50", f"trigger under the daily {b50} EMA", _D(level) < _D(e50),
                       f"{DT._px(level)} vs daily {b50} EMA {DT._px(e50)}",
                       f"a trigger under the daily {b50} EMA ({DT._px(e50)})")

    label = "broke the previous candle's low after the rally"
    if j is None:
        armed = fr.l[rth[-1]]
        plan = short_stop_plan(armed, hi)
        _apply_plan(r, plan, hi)
        r.update(state="forming", frame=tf, trigger=float(armed))
        r["criteria"] = head + [DT.crit("trigger_break", label, False, f"{DT._px(armed)} armed",
                                        "a later 5-minute candle under the previous candle's low"),
                                under_50(armed)]
        return r
    trigger = fr.l[j - 1]
    bt = fr.t[j]
    plan = short_stop_plan(trigger, hi)
    _apply_plan(r, plan, hi)
    r.update(frame=tf, trigger=float(trigger), entry_bar_t=bt, as_of_bar_t=fr.t[-1])
    in_window = DT._tod(bt) <= DT._open_plus(window)
    u50 = under_50(trigger)
    r["criteria"] = head + [
        DT.crit("trigger_break", label, True,
                f"broke {DT._px(trigger)} on the {DT.FRAME_TEXT[tf]} closing {DT._hm(bt)} ET", label),
        DT.crit("in_window", f"inside his candle window (first {window:g} minutes)", in_window,
                f"closed {DT._hm(bt)} ET", f"a break closing by {DT._open_plus(window).strftime('%H:%M')} ET"),
        u50,
        _stop_crit(plan),
    ]
    return _judge(r, F, plan, in_window=in_window, late_why=_late_why(window),
                  over_50_why=None if u50["ok"] else _over_50_why(trigger, e50),
                  fresh=j == len(fr.t) - 1)


def _judge(r: dict, F, plan: dict, *, in_window: bool, late_why: str, over_50_why: Optional[str],
           fresh: bool) -> dict:
    """The listing order of spec §3.4: no plan → none; too wide → listed; late → listed; over the 50 → listed (pullback
    only); a later 1-minute high at or over the stop → stopped; fresh → aplus; else triggered."""
    if plan["stop"] is None:
        r["state"], r["reason"] = "none", NO_HOD_REASON
        return r
    if plan["r_usd"] is None:
        r["state"], r["reason"] = "none", NO_PLAN_REASON
        return r
    if plan["too_wide"] is True:
        r["state"], r["listed_why"] = "listed", plan["why"]
    elif not in_window:
        r["state"], r["listed_why"] = "listed", late_why
    elif over_50_why is not None:
        r["state"], r["listed_why"] = "listed", over_50_why
    if r["state"] == "listed":
        return r
    if _stop_touched_after(F, r["entry_bar_t"], plan["stop"]):
        r["state"] = "stopped"
    else:
        r["state"] = "aplus" if fresh else "triggered"
    return r


# ── 🎢 parabolic short ────────────────────────────────────────────────────────────────────────────────────────────
def parabolic_short(F, facts, session_iso, *, prev_through_1m=None) -> dict:
    """SH6 + SH7: at least LUK_PARABOLIC_ADR_MULT × its daily range above the weekly 9 EMA, a gap up, then the first
    regular-session 1-minute candle (from the second) that closes under the open-anchored VWAP AND trades under the
    previous candle's low (both strict); trigger = that previous low. A break after LUK_PARABOLIC_WINDOW_MIN is LISTED."""
    setup = "parabolic_short"
    tf = LC.LUK_PARABOLIC_TRIGGER_FRAME
    window = LC.LUK_PARABOLIC_WINDOW_MIN
    r = _blank(setup, F)
    r["facts"]["window_text"] = _window_text(tf, window)
    _pass_through(r, facts)
    facts = facts or {}
    ok, head, why = _parabolic_daily(facts)
    r["criteria"] = list(head)
    if ok is not True:
        r["reason"] = why
        return r
    prior_close = facts.get("close")
    if not _finite(prior_close):
        r["reason"] = NOT_READY
        return r
    fr = DT._frame(F, tf)
    rth = DT._today_rth(fr)
    if not rth:
        r["reason"] = "no regular-session 1-minute candle yet"
        return r
    first = rth[0]
    gapped = _D(fr.o[first]) > _D(prior_close)
    head.append(DT.crit("gap_up", "gapped up", gapped, f"open {DT._px(fr.o[first])} vs prior close "
                                                      f"{DT._px(prior_close)}", "an open over the prior close"))
    r["criteria"] = list(head)
    if not gapped:
        r["reason"] = "no gap up today"
        return r
    r["facts"]["gap_pct"] = _gap_pct(F, prior_close)
    r["facts"]["frame_text"] = DT.FRAME_TEXT[tf]
    vw = rth_vwap(F)
    prev_low = _prev_low_level(fr)

    def level(j):
        v = vw.get(fr.t[j])
        return prev_low(j) if v is not None and _D(fr.c[j]) < _D(v) else None

    j = first_breakdown_after(fr, first, level)
    end = DT._open_plus(window)
    label = "closed under the open-anchored VWAP and broke the previous candle's low"
    if j is None:
        last = rth[-1]
        r["facts"]["vwap"] = vw.get(fr.t[last])
        if DT._tod(fr.t[last]) > end:
            r["reason"] = f"no breakdown inside his first {window:g} minutes"
            return r
        armed = fr.l[last]
        hi = LB.rth_high(F, None)
        plan = short_stop_plan(armed, hi)
        _apply_plan(r, plan, hi)
        r.update(state="forming", frame=tf, trigger=float(armed))
        r["criteria"] = head + [DT.crit("trigger_break", label, False, f"{DT._px(armed)} armed",
                                        "a 1-minute close under the VWAP that also trades under the previous low")]
        return r
    trigger = fr.l[j - 1]
    bt = fr.t[j]
    r["facts"]["vwap"] = vw.get(bt)
    hi = LB.rth_high(F, bt)
    plan = short_stop_plan(trigger, hi)
    _apply_plan(r, plan, hi)
    r.update(frame=tf, trigger=float(trigger), entry_bar_t=bt, as_of_bar_t=fr.t[-1])
    in_window = DT._tod(bt) <= end
    r["criteria"] = head + [
        DT.crit("trigger_break", label, True,
                f"broke {DT._px(trigger)} on the {DT.FRAME_TEXT[tf]} closing {DT._hm(bt)} ET", label),
        DT.crit("in_window", f"inside his first {window:g} minutes", in_window, f"closed {DT._hm(bt)} ET",
                f"a break closing by {end.strftime('%H:%M')} ET"),
        _stop_crit(plan),
    ]
    return _judge(r, F, plan, in_window=in_window, late_why=_late_why(window), over_50_why=None,
                  fresh=DT.is_fresh_1m(bt, prev_through_1m))


DETECTORS = {"pullback_short": pullback_short, "parabolic_short": parabolic_short}


def read_all(F, facts, session_iso, *, prev_through_1m=None) -> dict:
    """{setup: Read} in LC.LUK_SHORT_SETUPS order; a detector that raises reads `none` with its reason (never a crash)."""
    out = {}
    for setup in LC.LUK_SHORT_SETUPS:
        try:
            out[setup] = DETECTORS[setup](F, facts, session_iso, prev_through_1m=prev_through_1m)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk short detector %s failed: %s", setup, exc)
            r = _blank(setup, F)
            r["reason"] = f"read failed: {type(exc).__name__}"
            out[setup] = r
    return out


__all__ = ["SETUPS", "SRC_HOD", "daily_context", "short_stop_plan", "first_breakdown_after", "rth_vwap",
           "pullback_short", "parabolic_short", "DETECTORS", "read_all"]
