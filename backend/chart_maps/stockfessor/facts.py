"""🎓 Stock Fessor — the per-name day-1 facts the pass stores ONCE per session (SPEC stockfessor rev 5 §3.4 `facts.py`, WP-3
sf-pass, 2026-12-13). SHADOW ONLY.

Every reader is a house engine reused by name, injected so tests count calls:
  splits_since  drop10_tab.fetch_splits_strict (RAISES on a fault → None here; the URL carries the key, so the exception
                text is never logged — type name only)
  facts_for     prices.closed_daily_frame(sym, now=, period="2y", use_cache=False) → setup.day1_from — NO minute load of
                day 1 at all; the held / day-1 numbers are the NIGHTLY bar's (rev 5)
  float_for     gajjala_watch.float_read.section — display only (never a gate, never a network call)
  spx_for       SFR.SF_SPX_SYMBOL's prior close + its regular-hours minutes of the session — display only (S8 shown, never
                a gate)
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from chart_maps import drop10_tab
from chart_maps.gajjala import ledger as LG
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup
from daytrading import data
from sepa import prices

log = logging.getLogger("chart_maps.stockfessor.facts")

DAILY_PERIOD = "2y"            # MINE — §3.4 verbatim: enough rows for SFR.SF_W52_BARS (252) before day 1


def _iso(d) -> str:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else str(d)[:10]


def _num(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def splits_since(sym, day1: date, session: date, *, fetch=drop10_tab.fetch_splits_strict) -> Optional[dict]:
    """Splits executed in (day 1, day 2] → {"since", "to", "rows", "split"}; `split` True when any row's execution date is
    inside the window. ONE `fetch(sym, since_iso)` with since = day 1 + 1 day. A fault (the fetch raises) → None and ONE
    log line with the exception's TYPE NAME only (the URL carries the key)."""
    since = (day1 + timedelta(days=1)).isoformat()
    to = _iso(session)
    try:
        got = fetch(str(sym).upper(), since)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: split check failed for %s: %s", str(sym).upper(), type(exc).__name__)
        return None
    rows = [{"execution_date": str((r or {}).get("execution_date") or "")[:10],
             "split_from": _num((r or {}).get("split_from")), "split_to": _num((r or {}).get("split_to"))}
            for r in (got or []) if isinstance(r, dict)]
    rows = [r for r in rows if since <= r["execution_date"] <= to]
    return {"since": since, "to": to, "rows": rows, "split": bool(rows)}


def facts_for(sym, session: date, now, row: dict, *, daily=prices.closed_daily_frame) -> tuple:
    """(setup.Day1, None) | (None, why ∈ setup.DAY1_WHY). ONE `daily(sym, now=now, period="2y", use_cache=False)` →
    setup.day1_from(df, session, row). The daily read raising or answering None → "no_daily" (retried by the pass;
    type name only in the log). No minute load of day 1 — ever."""
    try:
        df = daily(str(sym).upper(), now=now, period=DAILY_PERIOD, use_cache=False)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: daily bars failed for %s: %s", str(sym).upper(), type(exc).__name__)
        return None, setup.DAY1_WHY[0]
    if df is None:
        return None, setup.DAY1_WHY[0]
    return setup.day1_from(df, session, row)


def float_for(names, session: date, now, *, section=None) -> dict:
    """{SYM: float shares | None} through gajjala_watch.float_read.section (stored reads only — display, never a gate).
    A fault → every name None (one log line)."""
    names = [str(s).upper() for s in names or [] if isinstance(s, str) and s.strip()]
    out = {s: None for s in names}
    if not names:
        return out
    try:
        if section is None:
            from chart_maps.gajjala_watch import float_read
            section = float_read.section
        blocks = section(names, session, now) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: float read failed: %s", type(exc).__name__)
        return out
    for s in names:
        b = blocks.get(s) if isinstance(blocks, dict) else None
        out[s] = _num(b.get("shares")) if isinstance(b, dict) else None
    return out


def spx_for(session: date, now, *, minutes=data.load_intraday, daily=prices.closed_daily_frame) -> Optional[dict]:
    """{"prev_close", "bars1"} of SFR.SF_SPX_SYMBOL: the last closed daily close BEFORE the session (one daily read) and
    the session's REGULAR-hours 1-minute list (one minute read, `LG.bars_from_frame`). Display only. Either read failing
    → None (type name only)."""
    sym = SFR.SF_SPX_SYMBOL
    siso = _iso(session)
    try:
        df = daily(sym, now=now, use_cache=False)
        prev = None
        if df is not None and len(df):
            idx = [str(d)[:10] for d in pd.DatetimeIndex(df.index).strftime("%Y-%m-%d")]
            before = [k for k, d in enumerate(idx) if d < siso]
            if before:
                prev = _num(df["close"].iloc[before[-1]])
        if prev is None or prev <= 0:
            return None
        raw = minutes(sym, session, include_premarket=False)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: %s read failed: %s", sym, type(exc).__name__)
        return None
    return {"prev_close": prev, "bars1": LG.bars_from_frame(raw)}
