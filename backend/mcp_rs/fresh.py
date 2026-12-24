"""🔌 The shared blocks of the read-only MCP (SPEC v2 mcp-ctx 2026-12-24 §2.1): `market_session`, `symbol_freshness`,
`plan`, `bar_times`, `coverage`. Pure functions over the house calendar and plan engines — every clock, window and
plan rule is IMPORTED (gajjala.alerts `_closes` / `bar_close_et` / `FRAME_MINUTES` / `max_entry_age_sec`,
gajjala.ledger `plan_of` / `fill_window`, luk.ledger `fill_window`, market_hours.gate `closed_reason`,
supply_demand.timeframes `HALF_DAYS`, daytrading.data `ET_PREMARKET_OPEN` / `ET_RTH_OPEN`, the scanners' window
constants). No Mongo, no logging, no envelope; nothing here is a gate or a threshold.

`phase` never comes from `timeframes.live_state` (it answers `rth` 13:00–16:00 on a half day — SPEC v2 §7 #9): it is
built from `alerts._closes(session)` here [C4]. `now` is converted to ET BEFORE `gate.closed_reason`, which reads the
weekday of the datetime it gets [C26].
"""
from __future__ import annotations

import math
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
STRATEGIES = ("gajjala", "luk", "luk_long", "luk_short", "stockfessor")
PHASES = ("premarket", "rth", "afterhours", "closed")
BAR_STATES = ("current", "behind", "unknown")
PLAN_STATES = ("ok", "zero_distance", "invalid", "missing")

SCANNER_VS_TRADE_NOTE = "scanner is running but the entry window is closed"
CLOSED_WINDOWS_REASON = "the market is closed today ({reason}); no scanner pass and no entry window"
NOT_RUNNING_REASON = "the scanner is not running; this is the last stored read"
NO_RECENT_BAR_REASON = "the pass itself read no recent bar"
STALE_PASS_REASON = ("the last pass is older than the board's own stale limit ({limit} s): the scanner may have "
                     "stopped; this is the last stored read")
BEHIND_REASON = "no newer bar stored: no trade printed, or the feed missed it — not known which"
NO_CARD_BAR_REASON = "the card serves no bar"
BEHIND_NOTE = "{n} of {m} cards have a last bar older than the pass"
NO_PASS_REASON = "no pass doc on file"
OTHER_SESSION_REASON = "the latest pass is of {got}, not the served session {want}; its counts are not served"
NOT_STORED_REASON = "the pass doc stores no {path}"
NO_CAP_REASON = "the gajjala board has no shortlist cap"
NOT_A_SCREEN_REASON = "the track record is not a screened list"
COVERAGE_BROKEN_REASON = ("the stored pass does not add up (universe ≠ screened + unscreened); served as stored, "
                          "not adjusted")
GG_UNSCREENED_REASON = "no print dated this session, or no prior close"
TRADE_RULE = "{who} entries from {frm} ET to {to} ET, never past the regular close ({src})"


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _aware(d: datetime) -> datetime:
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d


def _utc_iso(d: Optional[datetime]) -> Optional[str]:
    return None if d is None else _aware(d).astimezone(timezone.utc).isoformat()


def _parse_dt(v) -> Optional[datetime]:
    """An aware datetime from a datetime (naive = UTC, the Mongo client's) or an ISO string with any offset."""
    if isinstance(v, datetime):
        return _aware(v)
    if isinstance(v, str) and v.strip():
        s = v.strip().replace("Z", "+00:00")
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            return None
        return _aware(d)
    return None


def _t(v) -> dtime:
    return v if isinstance(v, dtime) else dtime.fromisoformat(str(v))


def _hm(v) -> str:
    return _t(v).strftime("%H:%M")


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _strategy(strategy: str) -> str:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    return "luk_long" if strategy == "luk" else strategy


def _at_et(day: date, t: dtime) -> datetime:
    return datetime.combine(day, t, tzinfo=ET)


# ── the windows (constants by name) ───────────────────────────────────────────────────────────────────────────────
def _scanner_clock(strategy: str) -> tuple:
    """(open, close) ET of the strategy's scanner pass window — the run modules' own constants (gajjala/run.in_window,
    luk/run.in_window, stockfessor rules), same clocks on a half day."""
    s = _strategy(strategy)
    if s == "gajjala":
        from chart_maps.gajjala import constants as GC
        return _t(GC.PASS_OPEN_ET), _t(GC.PASS_CLOSE_ET)
    if s in ("luk_long", "luk_short"):
        from chart_maps.luk import constants as LC
        return _t(LC.LUK_PASS_OPEN_ET), _t(LC.LUK_PASS_CLOSE_ET)
    from chart_maps.stockfessor import rules as SFR
    return _t(SFR.SF_PASS_OPEN_ET), _t(SFR.SF_PASS_CLOSE_ET)


def _trade_clock(strategy: str, day: date) -> tuple:
    """(from, to, rule) ET of the strategy's own entry window on `day`, cut at the regular close."""
    s = _strategy(strategy)
    if s == "gajjala":
        from chart_maps.gajjala import ledger as GL
        lo, hi = GL.fill_window(day)
        return lo, hi, TRADE_RULE.format(who="Gajjala", frm=_hm(lo), to=_hm(hi), src="gajjala.ledger.fill_window")
    if s in ("luk_long", "luk_short"):
        from chart_maps.luk import ledger as LL
        lo, hi = LL.fill_window(day)
        return lo, hi, TRADE_RULE.format(who="Luk", frm=_hm(lo), to=_hm(hi), src="luk.ledger.fill_window")
    from catalysts.medical.reaction import rth_close_time
    from chart_maps.stockfessor import rules as SFR
    lo, hi = _t(SFR.SF_WINDOW_FROM_ET), min(_t(SFR.SF_WINDOW_TO_ET), rth_close_time(day))
    return lo, hi, TRADE_RULE.format(who="Stock Fessor", frm=_hm(lo), to=_hm(hi),
                                     src="stockfessor.rules SF_WINDOW_FROM_ET / SF_WINDOW_TO_ET")


def market_session(strategy: str, now: datetime) -> dict:
    """SPEC v2 §2.1 `market_session` — the ET calendar day of `now` (not the board's session):
    {date, market_day, closed_reason, half_day, regular_open_utc, regular_close_utc, extended_close_utc, phase,
     scanner_window {open_utc, close_utc, is_open}, trade_window {open_utc, close_utc, is_open, rule}, note, reason}.
    On a closed day the times and both windows are null and `reason` says why."""
    from chart_maps.gajjala import alerts as GA
    from daytrading.data import ET_PREMARKET_OPEN, ET_RTH_OPEN
    from market_hours import gate
    from supply_demand.timeframes import HALF_DAYS
    s = _strategy(strategy)
    et = _aware(now).astimezone(ET)                              # [C26] ET first: the gate reads the weekday it gets
    day = et.date()
    closed = gate.closed_reason(et)
    out = {"date": day.isoformat(), "market_day": closed is None, "closed_reason": closed,
           "half_day": day.isoformat() in HALF_DAYS, "regular_open_utc": None, "regular_close_utc": None,
           "extended_close_utc": None, "phase": "closed", "scanner_window": None, "trade_window": None,
           "note": None, "reason": None}
    if closed is not None:
        out["reason"] = CLOSED_WINDOWS_REASON.format(reason=closed)
        return out
    rth_close, ext_close = GA._closes(day)
    pre_open = _at_et(day, ET_PREMARKET_OPEN)
    r_open, r_close, x_close = _at_et(day, ET_RTH_OPEN), _at_et(day, rth_close), _at_et(day, ext_close)
    if pre_open <= et < r_open:
        phase = "premarket"
    elif r_open <= et < r_close:
        phase = "rth"
    elif r_close <= et < x_close:
        phase = "afterhours"
    else:
        phase = "closed"
    s_open, s_close = _scanner_clock(s)
    minute = et.time().replace(second=0, microsecond=0)          # the run modules' own minute floor
    t_lo, t_hi, rule = _trade_clock(s, day)
    out.update(regular_open_utc=_utc_iso(r_open), regular_close_utc=_utc_iso(r_close),
               extended_close_utc=_utc_iso(x_close), phase=phase,
               scanner_window={"open_utc": _utc_iso(_at_et(day, s_open)), "close_utc": _utc_iso(_at_et(day, s_close)),
                               "is_open": s_open <= minute <= s_close},
               trade_window={"open_utc": _utc_iso(_at_et(day, t_lo)), "close_utc": _utc_iso(_at_et(day, t_hi)),
                             "is_open": t_lo <= et.time() < t_hi, "rule": rule})
    if out["scanner_window"]["is_open"] and not out["trade_window"]["is_open"]:
        out["note"] = SCANNER_VS_TRADE_NOTE
    return out


# ── bars ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _frame_min(frame: str) -> Optional[int]:
    from chart_maps.gajjala import alerts as GA
    m = GA.FRAME_MINUTES.get(frame) if isinstance(frame, str) else None
    return int(m) if m else None


def _close_et(stamp_et) -> Optional[datetime]:
    from chart_maps.gajjala import alerts as GA
    return GA.bar_close_et(stamp_et)


def bar_times(stamp_et, frame: str) -> dict:
    """{open_utc, close_utc} of a bar stamped by its ET CLOSE ("YYYY-MM-DD HH:MM", alerts.bar_close_et); open = close −
    alerts.FRAME_MINUTES[frame]. Unparseable stamp → both null; unknown frame → open null."""
    close = _close_et(stamp_et)
    if close is None:
        return {"open_utc": None, "close_utc": None}
    m = _frame_min(frame)
    return {"open_utc": _utc_iso(close - timedelta(minutes=m)) if m else None, "close_utc": _utc_iso(close)}


def _pass_newest_bar(bars_through_et, session_iso: Optional[str]) -> Optional[datetime]:
    """The pass's newest 5-minute bar close: the pass date + its "HH:MM" label (a full "YYYY-MM-DD HH:MM" stamp is
    read as it is). None when either is missing."""
    if not isinstance(bars_through_et, str) or not bars_through_et.strip():
        return None
    s = bars_through_et.strip()
    if len(s) >= 16:
        return _close_et(s)
    if not isinstance(session_iso, str) or len(session_iso) < 10:
        return None
    return _close_et(f"{session_iso[:10]} {s[:5]}")


def _floor_to_frame(close_et: datetime, frame_min: int) -> datetime:
    """The close of the last `frame_min` bar closed at or before `close_et` (bars close on the frame's grid from
    midnight ET: a 15m bar closed 10:45 is the newest 15m bar in a 10:55 pass) [C9]."""
    mins = close_et.hour * 60 + close_et.minute
    floored = mins - (mins % frame_min)
    return close_et.replace(hour=floored // 60, minute=floored % 60, second=0, microsecond=0)


def _variant_of(strategy: str):
    s = _strategy(strategy)
    if s in ("luk_long", "luk_short"):
        from chart_maps.luk.variant import LUK
        return LUK
    return None                                                     # GG5 (alerts.max_entry_age_sec's default)


def symbol_freshness(*, strategy, frame, bar_close_et, source, pass_at, read_at, bars_through_et, session_iso,
                     now) -> dict:
    """SPEC v2 §2.1 `symbol_freshness`. The rules, in order [C8, C9]: (1) session not today, or the scanner window
    closed → unknown; (2) no newest bar in the pass, or the pass's own lag (pass_at − its newest bar close) over
    alerts.max_entry_age_sec(variant) → unknown; (3) the card's last bar older than the pass's newest bar floored to
    the card's frame → behind; (4) else current. `current` is never said of a pass that is itself stale: before (3)
    and (4), `now − pass_at` over the board's own stale limit (gajjala.variant.stale_after_sec(variant), the served
    `pass.stale_after_sec`) → unknown [refix 2026-12-24: a dead scanner never reads current]."""
    from chart_maps.gajjala import alerts as GA
    now_a = _aware(now)
    close = _close_et(bar_close_et)
    m = _frame_min(frame)
    bt = bar_times(bar_close_et, frame)
    p_at = _parse_dt(pass_at)
    newest = _pass_newest_bar(bars_through_et, session_iso)
    lag = (p_at - newest).total_seconds() if (p_at is not None and newest is not None) else None
    out = {"bar": {"frame": frame, "open_utc": bt["open_utc"], "close_utc": bt["close_utc"],
                   "age_sec": round((now_a - close).total_seconds(), 1) if close is not None else None,
                   "source": source, "session": session_iso},
           "scanner": {"pass_at": _utc_iso(p_at) if p_at is not None else None,
                       "read_at": read_at.isoformat() if isinstance(read_at, datetime) else read_at,
                       "age_sec": round((now_a - p_at).total_seconds(), 1) if p_at is not None else None},
           "response_at": _utc_iso(now_a), "newest_bar_in_pass_utc": _utc_iso(newest),
           "newest_bar_lag_sec": round(lag, 1) if lag is not None else None,
           "bar_state": "unknown", "behind_sec": None, "reason": None,
           "computed_by": {"bar.age_sec": "mcp", "scanner.age_sec": "mcp", "newest_bar_lag_sec": "mcp",
                           "bar_state": "mcp", "behind_sec": "mcp"}}
    today = now_a.astimezone(ET).date().isoformat()
    ms = market_session(strategy, now_a)
    win = ms.get("scanner_window") or {}
    if not isinstance(session_iso, str) or session_iso[:10] != today or not win.get("is_open"):
        out["reason"] = NOT_RUNNING_REASON
        return out
    if newest is None or lag is None or lag > GA.max_entry_age_sec(_variant_of(strategy)):
        out["reason"] = NO_RECENT_BAR_REASON
        return out
    from chart_maps.gajjala import variant as GV
    stale_sec = GV.stale_after_sec(_variant_of(strategy))
    if (now_a - p_at).total_seconds() > stale_sec:
        out["reason"] = STALE_PASS_REASON.format(limit=stale_sec)
        return out
    if close is None or m is None:
        out["reason"] = NO_CARD_BAR_REASON
        return out
    floored = _floor_to_frame(newest, m)
    if close < floored:
        out.update(bar_state="behind", behind_sec=round((floored - close).total_seconds(), 1), reason=BEHIND_REASON)
        return out
    out["bar_state"] = "current"
    return out


# ── the plan ──────────────────────────────────────────────────────────────────────────────────────────────────────
def plan(trigger, stop, side: str) -> dict:
    """SPEC v2 §2.1 `plan` from gajjala.ledger.plan_of (shorts: plan_of(stop, trigger), as luk/short_gate.py does).
    A null / non-finite / ≤ 0 trigger or stop → `missing` (tested HERE first [C20]); plan_of `no_risk` →
    `zero_distance`; a remaining `no_plan` (a stop on the wrong side) → `invalid`; `ok` → risk_abs (plan_of's r) and
    risk_pct = risk_abs / trigger × 100 (computed by the MCP)."""
    if side not in ("long", "short"):
        raise ValueError(f"unknown side {side!r}")
    from chart_maps.gajjala import ledger as GL
    t, s = _num(trigger), _num(stop)
    out = {"trigger": t, "stop": s, "side": side, "state": "missing", "risk_abs": None, "risk_pct": None}
    if t is None or s is None or t <= 0 or s <= 0:
        return out
    word, r = GL.plan_of(t, s) if side == "long" else GL.plan_of(s, t)
    if word == "ok" and r:
        out.update(state="ok", risk_abs=round(float(r), 6), risk_pct=round(float(r) / t * 100.0, 4))
    elif word == "no_risk":
        out["state"] = "zero_distance"
    else:
        out["state"] = "invalid"
    return out


# ── coverage ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _get(d, path: str):
    cur = d
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _int(v) -> Optional[int]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, float) and (not math.isfinite(v) or not v.is_integer()):
        return None
    return int(v)


def _bars_block(b) -> Optional[dict]:
    if not isinstance(b, dict):
        return None
    return {k: _int(b.get(k)) for k in ("loaded", "no_bars", "failed", "over_budget")}


def _kind(board: str, sub: str) -> str:
    if board == "gajjala":
        return "gajjala"
    from chart_maps.luk import constants as LC
    if sub == LC.LUK_SHORT_SUB:
        return "luk_short"
    from chart_maps.luk import tab as LT                            # lazy: TRACK_SUB is the tab's own name
    if sub == LT.TRACK_SUB:
        return "track"
    return "luk_long"


COVERAGE_KEYS = ("universe_n", "screened_n", "unscreened_n", "read_n", "capped_n", "bars", "pass_errors_n",
                 "coverage_known")


def coverage(board: str, sub: str, pass_doc: Optional[dict], session_iso: str) -> tuple:
    """SPEC v2 §2.1 `coverage` → (dict, null_reasons). Numbers are COPIED from the latest pass doc only when its
    `date` is the served session; else null with the reason. `unscreened_n` is the one difference taken (Gajjala
    rows − dated_session, Luk short universe_n − facts_n); `universe_n = screened_n + unscreened_n` must hold, else
    `coverage_known: false` with the reason and the numbers as stored. `errors` are counted, never echoed."""
    kind = _kind(board, sub)
    out = {k: None for k in COVERAGE_KEYS}
    out["coverage_known"] = False
    reasons: dict = {}
    if kind == "track":
        for k in COVERAGE_KEYS[:-1]:
            reasons[f"coverage.{k}"] = NOT_A_SCREEN_REASON
        return out, reasons
    if not isinstance(pass_doc, dict):
        for k in COVERAGE_KEYS[:-1]:
            reasons[f"coverage.{k}"] = NO_PASS_REASON
        return out, reasons
    got = str(pass_doc.get("date") or "")[:10]
    if got != str(session_iso or "")[:10]:
        why = OTHER_SESSION_REASON.format(got=got or "no date", want=str(session_iso or "")[:10] or "unknown")
        for k in COVERAGE_KEYS[:-1]:
            reasons[f"coverage.{k}"] = why
        if kind == "gajjala":
            out.update(type_out_n=None, type_unknown_n=None, split_check_failed_n=None, split_held_n=None)
        return out, reasons

    def need(key: str, path: str):
        v = _int(_get(pass_doc, path))
        if v is None:
            reasons[f"coverage.{key}"] = NOT_STORED_REASON.format(path=path)
        return v

    if kind == "gajjala":
        uni, scr = need("universe_n", "counts.rows"), need("screened_n", "counts.dated_session")
        unscr = uni - scr if (uni is not None and scr is not None) else None
        out.update(universe_n=uni, screened_n=scr, unscreened_n=unscr, read_n=need("read_n", "n_read"),
                   bars=_bars_block(pass_doc.get("bars")),
                   type_out_n=need("type_out_n", "counts.type_out"),
                   type_unknown_n=need("type_unknown_n", "counts.type_unknown"),
                   split_check_failed_n=need("split_check_failed_n", "counts.split_failed"),
                   split_held_n=need("split_held_n", "counts.held_split"))
        reasons["coverage.capped_n"] = NO_CAP_REASON
        if unscr is not None:
            out["unscreened_reason"] = GG_UNSCREENED_REASON
        out["subset_notes"] = {"type_out_n": "dropped by security type", "type_unknown_n": "screened anyway",
                               "split_check_failed_n": "kept and read", "split_held_n": "held for a split check"}
    elif kind == "luk_long":
        scr, unscr = need("screened_n", "screens.screened_n"), need("unscreened_n", "screens.not_screened_n")
        uni = scr + unscr if (scr is not None and unscr is not None) else None
        if uni is None:
            reasons["coverage.universe_n"] = NOT_STORED_REASON.format(path="screens.screened_n + not_screened_n")
        out.update(universe_n=uni, screened_n=scr, unscreened_n=unscr, read_n=need("read_n", "n_read"),
                   capped_n=need("capped_n", "shortlist.capped_n"), bars=_bars_block(pass_doc.get("bars")))
    else:
        uni, scr = need("universe_n", "shorts.universe_n"), need("screened_n", "shorts.facts_n")
        unscr = uni - scr if (uni is not None and scr is not None) else None
        out.update(universe_n=uni, screened_n=scr, unscreened_n=unscr, read_n=need("read_n", "shorts.read_n"),
                   capped_n=need("capped_n", "shorts.cut_n"), bars=_bars_block(_get(pass_doc, "shorts.bars")))
    if out["unscreened_n"] is None and "coverage.unscreened_n" not in reasons:
        reasons["coverage.unscreened_n"] = "needs both the universe and the screened count"
    if out["bars"] is None:
        reasons["coverage.bars"] = NOT_STORED_REASON.format(path="bars")
    errs = pass_doc.get("errors")
    out["pass_errors_n"] = len(errs) if isinstance(errs, list) else _int(errs)
    if out["pass_errors_n"] is None:
        reasons["coverage.pass_errors_n"] = NOT_STORED_REASON.format(path="errors")
    trio = (out["universe_n"], out["screened_n"], out["unscreened_n"])
    if all(v is not None for v in trio):
        if trio[2] >= 0 and trio[0] == trio[1] + trio[2]:
            out["coverage_known"] = True
        else:
            reasons["coverage.coverage_known"] = COVERAGE_BROKEN_REASON
    else:
        reasons.setdefault("coverage.coverage_known", "a count is missing from the stored pass")
    return out, reasons


def behind_note(cards_fresh: list) -> Optional[str]:
    """`"{n} of {m} cards have a last bar older than the pass"` when any card is `behind` (never changes a status)."""
    m = len(cards_fresh)
    n = sum(1 for f in cards_fresh if isinstance(f, dict) and f.get("bar_state") == "behind")
    return BEHIND_NOTE.format(n=n, m=m) if n else None


__all__ = ["STRATEGIES", "PHASES", "BAR_STATES", "PLAN_STATES", "market_session", "symbol_freshness", "plan",
           "bar_times", "coverage", "behind_note", "SCANNER_VS_TRADE_NOTE", "NOT_RUNNING_REASON",
           "NO_RECENT_BAR_REASON", "STALE_PASS_REASON", "BEHIND_REASON", "BEHIND_NOTE", "ET"]
