"""🏁 the short side of 🥇 Luk's Track record — the price-reflection adapter and every short 🏁 sentence (BUILD SPEC
luk-shorts §3.6, package E, 2026-12-22). An adapter and words only, never a judge: the long grader in ledger.py
(`fill` / `walk` / `stop_r`) does all the math, unedited.

Ajay 2026-12-22 (his answers, verbatim): "Build the short section, display only? [yes]" · "Short stop: high of the day,
with a 5% cap like the longs? [yes]" · "When does a short count as closed on 🏁? First daily close above the 9 EMA,
which mirrors the longs, or at the 21 EMA? [close above the 9]".

THE REFLECTION. A short at prices p is the long engine at p′ = M − p with M = trigger + stop: trigger′ = stop and
stop′ = trigger (the plan's R is the same distance), a bar's high and low swap, a close above the 9 EMA becomes a close
below it. So the long fill (high′ ≥ trigger′, at max(trigger′, open′)) is the short fill (low ≤ trigger, at
min(trigger, open)); the long stop touch (low′ ≤ stop′) is the short stop touch (high ≥ stop); the long 3R / 5R flags
(high′ ≥ fill′ + mR) are lows at or under fill − mR; R is positive when price fell. Every price goes through
`gajjala.ledger._D` (the decimal the float prints as).

IN AND OUT [fixed: C3]. The stored walk (`prior`) holds REAL prices; it is reflected on the way IN and the result on
the way OUT (PRICE_KEYS only — `r`, `r_now`, `best_r`, the flags, the times and `sessions` are R / time numbers and are
never touched). A prior that already holds an exit is handed back as a plain copy with no arithmetic at all.

Recorded in shadow, never sent: there is no short alert. Operational accounting, never a backtest; UNMEASURED.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from chart_maps.gajjala.ledger import DUP_RULE_TEXT, _D, _num

from . import ledger as LL

PRICE_KEYS = ("exit_px", "last_close")                  # the only price fields of a walk dict


# ── the reflection ────────────────────────────────────────────────────────────────────────────────────────────────
def mirror(alert) -> Optional[Decimal]:
    """M = trigger + stop (Decimal) | None when either is not a finite number."""
    t, s = _num((alert or {}).get("trigger")), _num((alert or {}).get("stop"))
    if t is None or s is None:
        return None
    return _D(t) + _D(s)


def _ref(m: Decimal, x) -> Optional[float]:
    """M − x as a float; None stays None (and a non-number reads None)."""
    v = _num(x)
    return None if v is None else float(m - _D(v))


def reflect_alert(alert: dict) -> dict:
    """trigger′ = M − trigger = stop, stop′ = M − stop = trigger; every other key as is (a copy)."""
    a = dict(alert or {})
    a["trigger"], a["stop"] = (alert or {}).get("stop"), (alert or {}).get("trigger")
    return a


def reflect_bars(bars, m: Decimal) -> list:
    """(t, o, h, l, c, …) → (t, M−o, M−l, M−h, M−c, …): the high and the low swap; any trailing field as is."""
    out = []
    for b in bars or []:
        t, o, h, lo, c = b[:5]
        out.append((t, _ref(m, o), _ref(m, lo), _ref(m, h), _ref(m, c)) + tuple(b[5:]))
    return out


def reflect_days(days, m: Decimal) -> list:
    """Each day's bars reflected (reflect_bars); `close` and `ema9_close` reflected (None stays None)."""
    out = []
    for day in days or []:
        d = dict(day or {})
        d["bars"] = reflect_bars(d.get("bars"), m)
        d["close"] = _ref(m, d.get("close"))
        d["ema9_close"] = _ref(m, d.get("ema9_close"))
        out.append(d)
    return out


def reflect_walk(w, m: Decimal) -> Optional[dict]:
    """A COPY of the walk with PRICE_KEYS reflected (None stays None); its own inverse. None → None."""
    if not isinstance(w, dict):
        return None
    out = dict(w)
    for k in PRICE_KEYS:
        if k in out:
            out[k] = _ref(m, out[k])
    return out


# ── the long engine on the reflection ─────────────────────────────────────────────────────────────────────────────
def fill(alert: dict, bars_1m: list) -> Optional[dict]:
    """LL.fill on the reflection: the first bar (same rules: settle, session, window) whose LOW ≤ the trigger fills at
    min(trigger, open). fill_px is a real price. None = no entry (or no alert time / no ok short plan)."""
    m = mirror(alert)
    if m is None:
        return None
    f = LL.fill(reflect_alert(alert), reflect_bars(bars_1m, m))
    if not isinstance(f, dict):
        return None
    return dict(f, fill_px=_ref(m, f.get("fill_px")))


def walk(alert: dict, fill_: dict, days: list, prior: Optional[dict] = None) -> dict:
    """The short exits through LL.walk on the reflection: a high ≥ the stop → "stop" at the stop (r from the fill); a
    low ≤ fill − mR after the fill minute → the reached_{m}r flag; a daily close ABOVE the 9 EMA → "ema9_close" at that
    close. `prior` (the stored walk, real prices) is reflected in, the result out. An exited prior → a plain copy."""
    if isinstance(prior, dict) and prior.get("exit") in LL.EXITS:
        return dict(prior)
    m = mirror(alert)
    if m is None:                                               # no plan: the long engine hands the prior back as is
        return LL.walk({}, None, [], prior=prior)
    f2 = fill_
    if isinstance(fill_, dict) and _num(fill_.get("fill_px")) is not None:
        f2 = dict(fill_, fill_px=_ref(m, fill_.get("fill_px")))
    out = LL.walk(reflect_alert(alert), f2, reflect_days(days, m), prior=reflect_walk(prior, m))
    return reflect_walk(out, m)


def stop_r(trigger, stop, fill_px) -> Optional[float]:
    """The R of a short stop from the ACTUAL fill: (fill − stop) / (stop − trigger) — LL.stop_r(stop, trigger, M − fill)
    on the reflection. ≤ −1 from a fill at or under the trigger; None when the plan is not ok or the fill is not a
    finite number or is at or over the stop."""
    m = mirror({"trigger": trigger, "stop": stop})
    if m is None or _num(fill_px) is None:
        return None
    return LL.stop_r(stop, trigger, _ref(m, fill_px))


# ── every short 🏁 sentence (the .format names match the long templates; ledger.py picks the dict by side) ─────────
WORDS = {
    "title": ("🏁 Track record ↓ shorts — every 🥇 short A+ recorded in shadow, graded by the mirror of Luk's trade "
              "math · UNMEASURED"),
    # ledger.rule_text appends DUP_RULE_TEXT after .format, as on the long side
    "rule": ("Fill = the first 1-minute bar at least {settle} s after the record trading at or below the trigger, from "
             "the regular open. Stop = the recorded stop — the high of day at the breakdown — a touch; the R of a stop "
             "is measured from the actual fill, so a fill below the trigger loses more than one R. Exit = the stop or "
             "the first daily close above the {ema} EMA, whichever prints first — your call of 2026-12-22, the mirror "
             "of his long exit; his own habit is to cover into weakness within two to three days (0:12:15), which is "
             "not graded. The {partials} marks are flags at the fill minus that many R, not applied. One R = stop "
             "minus trigger: at most {cap:g}% of price and with no minimum, so an R can be a fraction of 1% — every "
             "row prints its R as a % of price. The record can print up to {lag} minutes after the breakdown candle "
             "closed (one Luk pass per {lag} minutes)."),
    # ledger.honesty_text appends DUP_RULE_TEXT after .format, as on the long side
    "honesty": ("Every row here was recorded in shadow and never sent — there is no short alert. Operational accounting "
                "of shadow records, not a backtest. A name whose daily facts arrive after its breakdown is never an "
                "A+, so this record under-counts. UNMEASURED until the strategy lab's {floor}-entry-week floor ({n} "
                "short entry weeks so far)."),
    "counts": ("{n} short A+ recorded · {filled} filled · {stopped} stopped · {ema9} closed above the {ema} EMA · "
               "{open} open · {mean} · {entry_weeks} of {floor} entry weeks"),
    "empty": "No 🥇 short A+ recorded in this span — shorts are recorded in shadow, never sent.",
    "fill": "shorted {px} at {hhmm}",
    "plan": "trigger {trigger} · stop {stop} (+{pct:.1f}%) · R ${r}",
    "exit_stop": "stopped {hhmm} · {r} · R = {pct:.1f}% of price",
    "exit_ema9": ("covered {md} — first daily close above the {ema} EMA · {r} · R = {pct:.1f}% of price · "
                  "{sessions}"),
    "exit_open": "open · {r} after {sessions} · R = {pct:.1f}% of price",
    "outcome_label": "Through the short exit (the stop or the first daily close above the {ema} EMA)",
    "charts_title": ("🥇 short A+ wins vs losses — every short A+ on the span, graded by the short exit · "
                     "UNMEASURED"),
    "chart_outcomes_title": "🥇 short A+ wins vs losses",
    "charts_lead": "short A+ through the short exit",
    "charts_empty": "No 🥇 short A+ on this span.",
    "charts_honesty": ("Every 🥇 short A+ on the span — all recorded in shadow — in one %, graded by the short exit: a "
                       "win is a closed row below its fill, a loss a closed row above it (a stop is one R up or more, "
                       "measured from the actual fill); open rows and a close exactly at the fill stay out of the %. "
                       "Operational accounting of shadow records, not a backtest; small n. UNMEASURED.")
                      + " " + DUP_RULE_TEXT,
    "side_note": ("Shorts are recorded in shadow and never sent. A short closes at its stop (the high of day) or on "
                  "the first daily close above the {ema} EMA — your call of 2026-12-22, the mirror of his long exit; "
                  "his own habit is to cover into weakness within two to three days (0:12:15). One R here is the "
                  "distance to the high of day: a {cap:g}% maximum and no minimum, so read each R beside its % of "
                  "price. Long and short rows are never pooled. UNMEASURED."),
}

__all__ = ["PRICE_KEYS", "mirror", "reflect_alert", "reflect_bars", "reflect_days", "reflect_walk", "fill", "walk",
           "stop_r", "WORDS"]
