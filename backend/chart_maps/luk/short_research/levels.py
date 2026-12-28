"""🥇 Luk short research — is the daily frame usable, and which prior lows sit under the price. PURE.

`frame_gate` is the one place a clock value enters (`now` = the trigger time, or the session's open for a screen): the
frame must end on the last market day, rebuild the stored daily facts, and hold no unadjusted split. `levels_at` then
returns the lows known before the session: daily and weekly swing lows no later daily close has gone under, and the
AVWAP of the run. For a parabolic the only level is the prior close's daily 21 EMA. "No prior low" is said only when
the frame was usable; otherwise the state is "unknown". Every number lives in `params.py`; nothing here is measured.
"""
from __future__ import annotations

import math
from datetime import timedelta
from typing import Optional

import pandas as pd

from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as D
from chart_maps.luk import weekly as W
from chart_maps.luk.short_research import params as SP
from ict.structure import swing_points_strict
from orderflow.signals import ema

GATE_OK = "ok"
GATE_STATES = (GATE_OK, "no_frame", "stale", "parity_failed", "jump_suspect")
WEEKLY_USABLE = ("ok", "split_unchecked")   # the second is accepted because the parity and jump tests ran on the frame
LV_OK, LV_UNKNOWN = "ok", "unknown"
PULLBACK, PARABOLIC = LC.LUK_SHORT_SETUPS
KIND_SWING, KIND_WEEKLY, KIND_AVWAP, KIND_EMA21 = "swing_low", "weekly_pivot_low", "avwap_run", "ema21_daily"
NOT_KNOWN = "prior lows not known"

_TARGET_EMA = f"ema{LC.LUK_SHORT_PULLBACK_EMAS[1]}"         # the daily 21 EMA (LUK 0:11:48, a target he names on silver)
_ONE_DAY = timedelta(days=1)


# ── the frame ────────────────────────────────────────────────────────────────────────────────────────────────────
def prior_rows(frame, before):
    """The daily rows dated strictly before `before`: sorted, one row per date, unusable rows dropped. None if none."""
    if frame is None or not len(frame):
        return None
    return W._clean(D.closed_before(frame, before), D.close_epoch(before))


def last_date(rows) -> Optional[str]:
    return None if rows is None else rows.index[-1].date().isoformat()


def jump_date(rows) -> Optional[str]:
    """The latest day whose close is at least SPLIT_JUMP_RATIO times the day before's, or that much smaller; None."""
    closes = [float(c) for c in rows["close"].iloc[-SP.AVWAP_LOOKBACK:]]
    days = rows.index[-SP.AVWAP_LOOKBACK:]
    for i in range(len(closes) - 1, 0, -1):
        a, b = closes[i - 1], closes[i]
        if min(a, b) <= 0 or max(a, b) / min(a, b) >= SP.SPLIT_JUMP_RATIO:
            return days[i].date().isoformat()
    return None


def _parity_miss(rows, facts) -> Optional[str]:
    """The first stored daily fact the frame does not rebuild within PARITY_TOL (a missing fact is a miss); None."""
    close = rows["close"]
    mine = [("close", float(close.iloc[-1]))] + [(f"ema{n}", float(ema(close, n).iloc[-1])) for n in SP.DAILY_EMAS]
    for key, v in mine:
        want = D._f((facts or {}).get(key))
        if want is None or not math.isfinite(want) or want <= 0 or abs(v / want - 1) > SP.PARITY_TOL:
            return key
    return None


def _daily_state(rows, facts, session) -> tuple:
    if rows is None:
        return "no_frame", "no daily bars"
    if not facts:
        return "no_frame", "no stored daily facts to check the bars against"
    last, prev = last_date(rows), D._prev_market_day(session).isoformat()
    if not last == str(facts.get("as_of") or "")[:10] == prev:
        return "stale", f"daily bars end {last}, facts {facts.get('as_of')}, last market day {prev}"
    miss = _parity_miss(rows, facts)
    if miss:
        return "parity_failed", f"daily bars do not rebuild the stored {miss}"
    jump = jump_date(rows)
    if jump:
        return "jump_suspect", f"close jump on {jump}, a split may be unadjusted"
    return GATE_OK, ""


def frame_gate(*, frame, facts, session, now, splits=None) -> dict:
    """{"state", "daily_ok", "weekly_ok", "why", "weekly", "weeks": complete weeks only, "as_of"}. `state` is the daily
    one; the weekly state is `weekly["state"]`."""
    rows = prior_rows(frame, session)
    state, why = _daily_state(rows, facts, session)
    weekly = W.context(rows, session, now, splits=splits)
    weekly_ok = weekly["state"] in WEEKLY_USABLE
    return {"state": state, "daily_ok": state == GATE_OK, "weekly_ok": weekly_ok,
            "why": why or ("" if weekly_ok else str(weekly["state_text"])), "weekly": weekly,
            "weeks": [w for w in (weekly["weeks"] or []) if w["complete"]], "as_of": last_date(rows)}


# ── the levels ───────────────────────────────────────────────────────────────────────────────────────────────────
def _unbroken(price, after: str, rows) -> bool:
    """No daily close dated after `after` is under `price` — one rule for daily and weekly lows."""
    later = rows["close"][rows.index > pd.Timestamp(after)]
    return not any(_D(c) < _D(price) for c in later)


def _level(price, kind, label, day, known_on) -> dict:
    return {"price": float(price), "kind": kind, "label": label, "date": day, "known_on": known_on}


def week_pivots(weeks: list) -> tuple:
    """(lows, highs) of complete weeks as [(index, price)]; week i is confirmed by week i + FRACTAL_WINDOW."""
    df = pd.DataFrame({name: [w[k] for w in weeks] for name, k in (("open", "o"), ("high", "h"), ("low", "l"),
                                                                   ("close", "c"))})
    return swing_points_strict(df, SP.FRACTAL_WINDOW)


def _swing_lows(rows) -> list:
    days = [t.date().isoformat() for t in rows.index]
    return [_level(p, KIND_SWING, f"swing low {days[i]}", days[i], days[i + SP.SWING_WINDOW])
            for i, p in swing_points_strict(rows, SP.SWING_WINDOW)[0] if _unbroken(p, days[i], rows)]


def _weekly_lows(weeks: list, rows) -> list:
    return [_level(p, KIND_WEEKLY, f"weekly low, week to {weeks[i]['through']}", weeks[i]["through"],
                   weeks[i + SP.FRACTAL_WINDOW]["through"])
            for i, p in week_pivots(weeks)[0] if _unbroken(p, weeks[i]["through"], rows)]


def _avwap_run(rows) -> list:
    """The AVWAP from the lowest low before the highest high of the last AVWAP_LOOKBACK rows, through the last row."""
    run = rows.iloc[-SP.AVWAP_LOOKBACK:]
    before = run.iloc[:int(run["high"].to_numpy().argmax())]
    if not len(before):
        return []
    run = run.iloc[int(before["low"].to_numpy().argmin()):]
    vol = float(run["volume"].sum())
    if vol <= 0:
        return []
    price = float(((run["high"] + run["low"] + run["close"]) / 3 * run["volume"]).sum()) / vol
    anchor = run.index[0].date().isoformat()
    return [_level(price, KIND_AVWAP, f"AVWAP from the {anchor} low", anchor, last_date(rows))]


def _set(state, why, levels, n) -> dict:
    return {"state": state, "why": why, "levels": sorted(levels, key=lambda x: -x["price"]), "sessions_n": n}


def levels_at(*, frame, facts, setup, gate) -> dict:
    """LevelSet, highest price first. `ok` with no levels is the only way to say "no prior low"."""
    if setup not in LC.LUK_SHORT_SETUPS:
        raise ValueError(f"unknown short setup {setup!r}")
    usable = gate["daily_ok"] and (setup == PARABOLIC or gate["weekly_ok"])
    rows = prior_rows(frame, D._as_date(gate["as_of"]) + _ONE_DAY) if usable else None
    if rows is None:
        return _set(LV_UNKNOWN, f"{NOT_KNOWN}: {gate['why']}", [], 0)
    if setup == PARABOLIC:
        price = D._f((facts or {}).get(_TARGET_EMA))
        if price is None:
            return _set(LV_UNKNOWN, "daily 21 EMA not known", [], 0)
        day = gate["as_of"]
        return _set(LV_OK, "", [_level(price, KIND_EMA21, "daily 21 EMA", day, day)], len(rows))
    return _set(LV_OK, "", _swing_lows(rows) + _weekly_lows(gate["weeks"], rows) + _avwap_run(rows), len(rows))


def nearest_below(levels: list, price, min_dist=0) -> Optional[dict]:
    """The highest level strictly under `price` and at least `min_dist` away; None."""
    under = [x for x in levels if _D(x["price"]) < _D(price) and _D(price) - _D(x["price"]) >= _D(min_dist)]
    return max(under, key=lambda x: x["price"]) if under else None
