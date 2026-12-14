"""🎓 Stock Fessor — the per-name day-1 facts the pass stores ONCE per session (SPEC stockfessor rev 5 §3.4 `facts.py`, WP-3
sf-pass, 2026-12-13). SHADOW ONLY.

Every reader is a house engine reused by name, injected so tests count calls:
  splits_since  drop10_tab.fetch_splits_strict (RAISES on a fault → None here; the URL carries the key, so the exception
                text is never logged — type name only)
  facts_for     prices.closed_daily_frame(sym, now=, period="2y", use_cache=False) → setup.day1_from — NO minute load of
                day 1 at all; the held / day-1 numbers are the NIGHTLY bar's (rev 5)
  float_for     gajjala_watch.float_read.blocks — the STRICT stored read (never a network call) + float_read.is_stale →
                {SYM: {"shares", "src"} | None}; the float filter's input (2026-12-14, run._float_step). A fault RAISES —
                never read as "no float on file"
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


FLOAT_SRC = "float"     # context._yf_read's `src` for Yahoo's FLOAT figure (a key of float_read.FLOAT_SOURCE_WORDS) — the ONLY source that can read "at or over": shares outstanding is an upper bound on the float [C3]


def _float_blocks(names, session, now) -> dict:
    """gajjala_watch.float_read.blocks — the STRICT core of `section` (stored reads only). RAISES on a fault."""
    from chart_maps.gajjala_watch import float_read as FR
    return FR.blocks(names, session, now, None, st=FR._store(), lookup=FR._status_lookup())


def _float_stale(block, now) -> bool:
    """gajjala_watch.float_read.is_stale(block, now) — a Yahoo read whose own as_of is at least the cache TTL old (an
    expired row served under a 429 marker) [C5]. `now` must be aware (the pass's is); a naive one raises → a fault."""
    from chart_maps.gajjala_watch import float_read as FR
    return bool(FR.is_stale(block, now))


def float_for(names, session: date, now, *, blocks=None, stale=None) -> dict:
    """{SYM: {"shares": int, "src": str | None} | None} — the float filter's input; every name asked is a key.
    None = unknown: no block on file, a non-dict block, tab._float_shares_of(block) None (a suspect float under
    GC.FLOAT_SUSPECT_POLICY "ineligible", shares ≤ 0, no number), or a stale block. STRICT: a fault in `blocks` or
    `stale` RAISES (one log line, the TYPE NAME only) — never swallowed into None; a non-dict answer raises TypeError.
    No names → {} and NO read. `src` is passed through unjudged — the comparison and the source rule live in
    run._float_step only."""
    names = [str(s).upper() for s in names or [] if isinstance(s, str) and s.strip()]
    if not names:
        return {}
    read = blocks if blocks is not None else _float_blocks
    is_stale = stale if stale is not None else _float_stale
    try:
        from chart_maps.gajjala import tab
        got = read(names, session, now)
        if not isinstance(got, dict):
            raise TypeError("float blocks answer is not a dict")
        out: dict = {}
        for s in names:
            b = got.get(s)
            shares = tab._float_shares_of(b) if isinstance(b, dict) else None
            if shares is None or is_stale(b, now):
                out[s] = None
                continue
            out[s] = {"shares": shares, "src": b.get("src")}
        return out
    except Exception as exc:
        log.warning("stockfessor: float read failed: %s", type(exc).__name__)
        raise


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
