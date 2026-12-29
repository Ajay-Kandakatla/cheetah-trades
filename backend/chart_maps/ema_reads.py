"""The four daily EMA 9 / 21 / 50 reads — Location, Slope, Order, Compression (Ajay via Dot 2026-12-28).

The ask: "the lesson's four reads — Location, Slope, Order, Compression — should be actual computed figures".

FACTS ONLY. No threshold, no verdict, no gate, no side. Compression narrowing is not called bullish or bearish.
The Luk 50 / 150 tier (`chart_maps.luk.tiers`) is a different rule and reads nothing from here.

  Location     close against each EMA: the EMA, close − EMA, (close / EMA − 1) × 100, above / below / at
  Slope        each EMA's change over EMA_READ_LOOKBACK completed bars: (EMA_now / EMA_then − 1) × 100,
               rising / falling / flat
  Order        the three EMAs from highest to lowest, ">" between different values and "=" between equal ones
  Compression  100 × (highest EMA − lowest EMA) / the same bar's close, now, one bar back and EMA_READ_LOOKBACK bars
               back; narrowing / widening / same

FULL PRECISION. Every figure is served unrounded and every word is decided on the unrounded figures with the house
decimal compare (`chart_maps.gajjala.ledger._D`, the compare `tier_of` uses), so a word can never come from rounding.

COMPLETED BARS ONLY. The caller passes closes of bars already proven closed (`sepa.short_term.bars.closed`). An EMA of
span N is unknown with fewer than N bars (the house rule in `luk.daily`); each fact that needs an unknown input is
unknown by itself. A missing, non-finite or non-positive close, a scale jump or an unadjusted split makes the whole
read unknown with its reason.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

EMA_READ_SPANS = (9, 21, 50)                # Ajay via Dot 2026-12-28 — "the four daily 9/21/50 reads". UNMEASURED
EMA_READ_LOOKBACK = 5                       # Ajay via Dot 2026-12-28 — "EMA_now/EMA_5_completed_sessions_ago". UNMEASURED
DAILY, WEEKLY = "daily", "weekly"
BASIS_TEXT = {DAILY: "daily completed bars", WEEKLY: "weekly completed weeks"}
UNIT = {DAILY: "sessions", WEEKLY: "weeks"}
ABOVE, BELOW, AT = "above", "below", "at"
RISING, FALLING, FLAT = "rising", "falling", "flat"
NARROWING, WIDENING, SAME = "narrowing", "widening", "same"
UNKNOWN = "unknown"
BAD_CLOSE = "a close is missing or not a positive number"
NO_BARS = "no completed bars"
READ_KEYS = ("state", "reason", "basis", "basis_text", "as_of", "bars", "lookback", "close", "emas", "order",
             "compression")
EMA_KEYS = ("span", "value", "diff", "pct", "side", "then", "chg_pct", "slope")


def _d(x):
    from chart_maps.gajjala.ledger import _D
    return _D(x)


def _cmp(a: float, b: float) -> int:
    da, db = _d(a), _d(b)
    return (da > db) - (da < db)


def ema_series(closes: list, span: int) -> list:
    """`ewm(span, adjust=False)` (the app's one EMA, `orderflow.signals.ema`) at full precision; the first span − 1
    points are None — fewer than `span` bars is a seed, not that average."""
    import pandas as pd
    from orderflow.signals import ema
    vals = ema(pd.Series([float(c) for c in closes], dtype="float64"), int(span)).tolist()
    return [None if i < int(span) - 1 else float(v) for i, v in enumerate(vals)]


def unknown(reason: str, *, basis: str = DAILY, as_of=None, bars: int = 0) -> dict:
    out = dict.fromkeys(READ_KEYS)
    out.update(state=UNKNOWN, reason=reason, basis=basis, basis_text=BASIS_TEXT[basis], as_of=_iso(as_of), bars=bars,
               lookback=EMA_READ_LOOKBACK, emas=[], order=None, compression=None)
    return out


def _iso(d) -> Optional[str]:
    if d is None:
        return None
    return d.isoformat() if isinstance(d, date) else str(d)[:10]


def _spread(series: dict, closes: list, i: int) -> Optional[float]:
    """Compression at bar `i`: 100 × (max EMA − min EMA) / that bar's close. None when the bar or an EMA is missing."""
    if i < 0 or i >= len(closes):
        return None
    vals = [series[n][i] for n in EMA_READ_SPANS]
    if any(v is None for v in vals):
        return None
    return 100.0 * (max(vals) - min(vals)) / closes[i]


def _width(now: Optional[float], then: Optional[float]) -> str:
    if now is None or then is None:
        return UNKNOWN
    c = _cmp(now, then)
    return NARROWING if c < 0 else (WIDENING if c > 0 else SAME)


def order_of(values: dict) -> Optional[dict]:
    """{"text": "9 > 21 > 50", "strict": True, "spans": [9, 21, 50]} — highest first; equal values joined by "=" in
    span order. None when an EMA is unknown."""
    if any(values.get(n) is None for n in EMA_READ_SPANS):
        return None
    spans = sorted(EMA_READ_SPANS, key=lambda n: (-_d(values[n]), n))
    text, strict = str(spans[0]), True
    for a, b in zip(spans, spans[1:]):
        eq = _cmp(values[a], values[b]) == 0
        strict = strict and not eq
        text += f" {'=' if eq else '>'} {b}"
    return {"text": text, "strict": strict, "spans": list(spans)}


def read(closes: Iterable, *, basis: str = DAILY, as_of=None, unknown_reason: Optional[str] = None) -> dict:
    """The four reads on the LAST of `closes` (completed bars, oldest first)."""
    raw = list(closes or [])
    if unknown_reason:
        return unknown(unknown_reason, basis=basis, as_of=as_of, bars=len(raw))
    if not raw:
        return unknown(NO_BARS, basis=basis, as_of=as_of)
    vals = []
    for c in raw:
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
            return unknown(BAD_CLOSE, basis=basis, as_of=as_of, bars=len(raw))
        vals.append(float(c))
    n, k = len(vals), EMA_READ_LOOKBACK
    last = n - 1
    close = vals[last]
    series = {s: ema_series(vals, s) for s in EMA_READ_SPANS}
    emas = []
    for s in EMA_READ_SPANS:
        v = series[s][last]
        then = series[s][last - k] if last - k >= 0 else None
        row = dict.fromkeys(EMA_KEYS)
        row.update(span=s, value=v, side=UNKNOWN, slope=UNKNOWN, then=then)
        if v is not None:
            c = _cmp(close, v)
            row.update(diff=close - v, pct=(close / v - 1.0) * 100.0,
                       side=ABOVE if c > 0 else (BELOW if c < 0 else AT))
            if then is not None:
                c2 = _cmp(v, then)
                row.update(chg_pct=(v / then - 1.0) * 100.0,
                           slope=RISING if c2 > 0 else (FALLING if c2 < 0 else FLAT))
        emas.append(row)
    now = _spread(series, vals, last)
    comp = None
    if now is not None:
        prev, back = _spread(series, vals, last - 1), _spread(series, vals, last - k)
        comp = {"pct": now, "prev_pct": prev, "back_pct": back, "vs_prev": _width(now, prev),
                "vs_back": _width(now, back)}
    out = dict.fromkeys(READ_KEYS)
    out.update(state="ok", reason=None, basis=basis, basis_text=BASIS_TEXT[basis], as_of=_iso(as_of), bars=n,
               lookback=k, close=close, emas=emas, order=order_of({s: series[s][last] for s in EMA_READ_SPANS}),
               compression=comp)
    return out


def split_reason(df, splits) -> Optional[str]:
    """Why a closed frame cannot be read: a scale jump or an unadjusted split (`cross.split_read`, the one engine).
    None = readable. A read that cannot run is a reason, never a pass."""
    try:
        from sepa.short_term import cross as CR
        sp = CR.split_read(CR.Bars(df), 0, list(splits or []))
    except Exception as exc:                                    # noqa: BLE001
        return f"split read failed ({type(exc).__name__})"
    return (sp.get("reason") or "split questionable") if sp.get("unreadable") else None


def from_closed(got: dict, *, splits=None, unknown_reason: Optional[str] = None) -> dict:
    """{"daily": read, "weekly": read} from a `sepa.short_term.bars.closed` result. Weekly = the closes of COMPLETE
    weeks only (`bars.weeks` / `completed`); the developing week never enters."""
    from sepa.short_term import bars as SB
    df = (got or {}).get("closed")
    as_of = (got or {}).get("as_of")
    if df is None or len(df) == 0:
        why = unknown_reason or (got or {}).get("reason") or NO_BARS
        return {DAILY: unknown(why), WEEKLY: unknown(why, basis=WEEKLY)}
    why = unknown_reason or split_reason(df, splits)
    daily = read([float(c) for c in df["close"]], as_of=as_of, unknown_reason=why)
    try:
        wk = SB.completed(SB.weeks(got))
        weekly = read([w["c"] for w in wk], basis=WEEKLY, as_of=wk[-1]["end"] if wk else None, unknown_reason=why)
    except Exception as exc:                                    # noqa: BLE001
        weekly = unknown(f"weekly bars not read ({type(exc).__name__})", basis=WEEKLY)
    return {DAILY: daily, WEEKLY: weekly}


# ── the expected closed session ───────────────────────────────────────────────────────────────────────────────
def expected_session(now: datetime) -> date:
    """The newest market day whose regular close (13:00 on a half day) plus the house settle time is at or before
    `now` — `mcp_rs.bars_ro.close_epoch` + `settle_sec`, the one closed-bar clock."""
    from catalysts.medical.reaction import is_market_day, prev_market_day
    from mcp_rs import bars_ro
    ts = now.timestamp()
    d = now.astimezone(ET).date()
    if not is_market_day(d):
        d = prev_market_day(d)
    for _ in range(15):
        if ts >= bars_ro.close_epoch(d) + bars_ro.settle_sec():
            return d
        d = prev_market_day(d)
    return d


# ── many names in ONE read (Hot Sectors drilldown) ─────────────────────────────────────────────────────────────
EMA_READS_ON = False                        # MINE (HIS CALL) — Ajay via Dot 2026-12-28: the four reads in Hot Sectors. False = the route serves {"state": "off"} and the page draws nothing. UNMEASURED
EMA_READS_MAX_SYMBOLS = 60                  # MINE — transport cap of one request (one bars find); the answer says how many were asked and read. Not a rule. UNMEASURED
OFF = {"state": "off"}
STALE = "last completed bar is older than the expected session"
NOT_CLOSED = "the session's bar is on file but not proven closed"
NO_SAVED_BARS = "no saved daily bars"
MANY_KEYS = ("state", "as_of", "basis_text", "weekly_text", "lookback", "asked", "read", "not_read", "max",
             "split_list_read", "etf", "etf_note", "reads", "fault_text")


def _syms(symbols) -> list:
    out, seen = [], set()
    for s in symbols or []:
        t = str(s or "").strip().upper()
        if t and t not in seen and len(t) <= 12 and all(ch.isalnum() or ch in ".-" for ch in t):
            seen.add(t)
            out.append(t)
    return out


def reads_of_meta(meta, expected: date, *, splits=None) -> dict:
    """{"daily", "weekly"} of one saved frame as of the expected closed session. A missing frame, an unproven or
    older last bar is unknown with its reason; nothing is read off a bar that is not the expected one."""
    from sepa.short_term import bars as SB
    if not meta or meta.get("frame") is None or len(meta["frame"]) == 0:
        return from_closed({}, unknown_reason=NO_SAVED_BARS)
    got = SB.closed(meta, as_of=expected)
    part = got.get("partial")
    if isinstance(part, dict) and str(part.get("date") or "")[:10] == expected.isoformat():
        return from_closed(got, unknown_reason=NOT_CLOSED)
    if got.get("as_of") is None:
        return from_closed(got)
    if got["as_of"] < expected:
        return from_closed(got, unknown_reason=f"{STALE} ({got['as_of'].isoformat()}, expected {expected.isoformat()})")
    return from_closed(got, splits=splits)


def many_unavailable(text: str) -> dict:
    out = dict.fromkeys(MANY_KEYS)
    out.update(state="unavailable", basis_text=BASIS_TEXT[DAILY], weekly_text=BASIS_TEXT[WEEKLY],
               lookback=EMA_READ_LOOKBACK, asked=0, read=0, not_read=[], max=EMA_READS_MAX_SYMBOLS, reads={},
               fault_text=text)
    return out


def reads_for(symbols, *, sector: Optional[str] = None, now=None, frames_fn=None, splits_fn=None) -> dict:
    """The four reads of up to EMA_READS_MAX_SYMBOLS names plus, when `sector` has one in
    `rotation.tracker.SECTOR_ETF`, that sector's ETF — ONE bars find and ONE splits find, no fetch, no write.
    OFF → {"state": "off"} and nothing is read."""
    if not EMA_READS_ON:
        return dict(OFF)
    from rotation.tracker import SECTOR_ETF
    asked = _syms(symbols)
    take, rest = asked[:EMA_READS_MAX_SYMBOLS], asked[EMA_READS_MAX_SYMBOLS:]
    etf = SECTOR_ETF.get(str(sector or "").strip()) if sector else None
    want = sorted(set(take) | ({etf} if etf else set()))
    if not want:
        return many_unavailable("No symbol was asked for.")
    expected = expected_session(now or datetime.now(ET))
    try:
        if frames_fn is None:
            from sepa.short_term.bars import load as frames_fn
        frames = frames_fn(want) or {}
    except Exception as exc:                                    # noqa: BLE001
        return many_unavailable(f"Saved daily bars could not be read ({type(exc).__name__}).")
    try:
        if splits_fn is None:
            from sepa.short_term.build import load_splits as splits_fn
        splits = splits_fn(want)
    except Exception:                                           # noqa: BLE001
        splits = None
    sp = splits or {}
    out = dict.fromkeys(MANY_KEYS)
    out.update(state="ok", as_of=expected.isoformat(), basis_text=BASIS_TEXT[DAILY], weekly_text=BASIS_TEXT[WEEKLY],
               lookback=EMA_READ_LOOKBACK, asked=len(asked), read=len(take), not_read=rest,
               max=EMA_READS_MAX_SYMBOLS, split_list_read=splits is not None, etf=etf,
               etf_note=(None if etf else ("no sector ETF mapped" if sector else None)),
               reads={s: reads_of_meta(frames.get(s), expected, splits=sp.get(s)) for s in want}, fault_text=None)
    return out
