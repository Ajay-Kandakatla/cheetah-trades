"""🔌 Daily bars for the read-only MCP: ONE closed-bar rule for every reader of `price_cache` (spec mcp-ctx 2026-12-24
§2.0 rule 6, WP-4; WP-5 imports `closed_split`).

Bars come ONLY through `sepa.prices.cached_frame_meta` (a read, never a fetch, never a write). Never `load_prices`,
`closed_daily_frame`, `history_for_symbol` or `earnings_watch`: they can fetch. The handle `cached_frame_meta` reads is
the process `ReadDb["price_cache"]` that `db.install_process_guards` presets (§3.1); when no handle is installed this
module refuses to read rather than let `prices._get_mongo` open its own client (`load_meta`).

THE RULE. `d` = the day of the doc's last bar — the date part of its stored stamp (00:00 / 02:00 / 04:00 / 05:00), as
in `prices._stored_day`, never converted to ET. `close(d)` = `catalysts.medical.reaction.rth_close_time(d)` in ET (13:00
on a half day). The last bar is CLOSED only when `cached_at ≥ close(d) + LC.LUK_DAILY_TRUST_AFTER_SEC`; otherwise it
leaves the closed frame and is served apart as `{…bar, partial: true, partial_as_of}` — for an earlier day as well as
today. `luk/daily.trusted_through` is NOT reused: it fixes 16:00.

`closed_basis` beside the last closed bar: `written_after_close` when it is the doc's last bar and passed the rule; else
`not_provable` — `cached_at` proves only the doc's LAST bar (`patch_latest_closes` re-stamps a doc without rewriting the
bars under it, `chart_maps/luk/daily.py:7-24`). `cached_at` 0 / missing / not a number → the history is marked bad.

Also here, so every reader shares one implementation: the daily EMA block, the weekly completed / developing split,
returns on a common last date, and liquidity. Pure functions over frames; nothing here logs, locks or builds an envelope.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

BASIS_AFTER_CLOSE = "written_after_close"
BASIS_NOT_PROVABLE = "not_provable"
NOT_PROVABLE_REASON = ("a later bar re-stamped this record; the bar is normally corrected the next day but the store "
                       "does not say so")
BAD_HISTORY_REASON = "this price history was marked bad and is waiting for a refetch"
NO_HISTORY_REASON = "no price history stored for this symbol"
NO_HANDLE_REASON = "the price store handle is not installed in this process"
NO_CLOSED_REASON = "no closed daily bar stored"
INSUFFICIENT_HISTORY = "insufficient history"            # = sepa.adr.liquidity_check's own reason text
EMA_SPANS_DAILY = (9, 21, 50, 150)                       # = luk_daily.facts ema9/21/50/150 (luk/daily.py), the house set
EMA_SPANS_WEEKLY = (9, 21)                               # spec §2.3: "EMA 9/21 through it"
EMA_TOO_SHORT = "fewer closed bars than the EMA span"
SLOPE_NONE = "fewer closed bars than the slope window, or an EMA value missing"
TREND_NONE = "fewer than two EMAs could be computed"


# ── the rule ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _f(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def stored_day(ts) -> Optional[date]:
    """The bar's day = the date part of its stored stamp (`prices._stored_day`), never an ET conversion."""
    from sepa import prices
    iso = prices._stored_day({"date": ts})
    try:
        return date.fromisoformat(iso[:10]) if iso else None
    except ValueError:
        return None


def close_epoch(d: date) -> float:
    """The regular close of `d` in ET (13:00 on a half day) as epoch seconds."""
    from catalysts.medical.reaction import rth_close_time
    return datetime.combine(d, rth_close_time(d), tzinfo=ET).timestamp()


def settle_sec() -> float:
    from chart_maps.luk import constants as LC
    return float(LC.LUK_DAILY_TRUST_AFTER_SEC)


def is_bad_cached_at(cached_at) -> bool:
    c = _f(cached_at)
    return c is None or c <= 0


def iso_epoch(sec) -> Optional[str]:
    c = _f(sec)
    if c is None or c <= 0:
        return None
    return datetime.fromtimestamp(c, tz=timezone.utc).isoformat()


def bar_row(ts, row) -> dict:
    """One daily bar as served: {date, open, high, low, close, volume}; `date` = the stored day."""
    d = stored_day(ts)
    return {"date": d.isoformat() if d else None, "open": _f(row["open"]), "high": _f(row["high"]),
            "low": _f(row["low"]), "close": _f(row["close"]), "volume": _f(row["volume"])}


def closed_split(frame, cached_at: float) -> dict:
    """{"closed": df, "partial": None|{…bar, partial: True, partial_as_of}, "closed_basis", "reason"} — rule 6.

    `closed` is None when the history is marked bad (`cached_at` 0 / missing) or no bar is stored; an empty frame when
    the only bar is partial. `closed_basis` describes the LAST bar of `closed` (None when there is none); `reason`
    explains a `not_provable` basis or a missing frame."""
    if frame is None or len(frame) == 0:
        return {"closed": None, "partial": None, "closed_basis": None, "reason": NO_HISTORY_REASON}
    if is_bad_cached_at(cached_at):
        return {"closed": None, "partial": None, "closed_basis": None, "reason": BAD_HISTORY_REASON}
    c = float(cached_at)
    last_ts = frame.index[-1]
    d = stored_day(last_ts)
    if d is not None and c >= close_epoch(d) + settle_sec():
        return {"closed": frame, "partial": None, "closed_basis": BASIS_AFTER_CLOSE, "reason": None}
    partial = bar_row(last_ts, frame.iloc[-1])
    partial.update(partial=True, partial_as_of=iso_epoch(c))
    closed = frame.iloc[:-1]
    if len(closed) == 0:
        return {"closed": closed, "partial": partial, "closed_basis": None, "reason": NO_CLOSED_REASON}
    return {"closed": closed, "partial": partial, "closed_basis": BASIS_NOT_PROVABLE, "reason": NOT_PROVABLE_REASON}


def load_meta(symbol: str) -> tuple:
    """(meta | None, reason | None) through `prices.cached_frame_meta`. Never called without an installed handle: a
    cold `prices._get_mongo` would try to open its own client."""
    from sepa import prices
    if getattr(prices, "_mongo_coll", None) is None:
        return None, NO_HANDLE_REASON
    meta = prices.cached_frame_meta(symbol)
    if not isinstance(meta, dict) or meta.get("frame") is None:
        return None, NO_HISTORY_REASON
    return meta, None


def load_split(symbol: str) -> dict:
    """`closed_split` of the symbol's stored doc + {"frame", "cached_at", "ok", "status_reason"}. `ok` False → the
    reader serves `no_data` with `status_reason`."""
    meta, why = load_meta(symbol)
    if meta is None:
        return {"ok": False, "status_reason": why, "frame": None, "cached_at": None, "closed": None, "partial": None,
                "closed_basis": None, "reason": why}
    sp = closed_split(meta["frame"], meta.get("cached_at"))
    sp.update(frame=meta["frame"], cached_at=meta.get("cached_at"))
    if sp["closed"] is None:
        sp.update(ok=False, status_reason=sp["reason"])
    else:
        sp.update(ok=True, status_reason=None)
    return sp


def last_closed_bar(sp: dict) -> Optional[dict]:
    """The last closed bar with its `closed_basis` (and the reason of a `not_provable` one); None when there is none."""
    closed = sp.get("closed")
    if closed is None or len(closed) == 0:
        return None
    b = bar_row(closed.index[-1], closed.iloc[-1])
    b["closed_basis"] = sp.get("closed_basis")
    if sp.get("closed_basis") == BASIS_NOT_PROVABLE:
        b["closed_basis_reason"] = NOT_PROVABLE_REASON
    return b


def last_day(df) -> Optional[date]:
    if df is None or len(df) == 0:
        return None
    return stored_day(df.index[-1])


def cut_through(df, d: date):
    """`df` without any bar whose stored day is after `d`."""
    if df is None or len(df) == 0:
        return df
    keep = [stored_day(ts) is not None and stored_day(ts) <= d for ts in df.index]
    return df[keep]


# ── daily EMA block ───────────────────────────────────────────────────────────────────────────────────────────────
def ema_series(closes: list, span: int) -> list:
    """`orderflow.signals.ema` (the one definition) over `closes`; points before the span'th close are None (a seed is
    not a `span`-period average — the `ema_frames.ema_values` rule)."""
    import pandas as pd
    from orderflow.signals import ema
    vals = [float(c) for c in closes]
    if not vals:
        return []
    ser = ema(pd.Series(vals), int(span)).tolist()
    return [None if i < int(span) - 1 or not math.isfinite(v) else float(v) for i, v in enumerate(ser)]


def trend_words(values: dict) -> Optional[str]:
    """The ordering in words, highest first ("9 over 21 over 50") — a description, never a verdict."""
    have = [(k, v) for k, v in values.items() if v is not None]
    if len(have) < 2:
        return None
    have.sort(key=lambda kv: (-kv[1], int(kv[0])))
    return " over ".join(k for k, _v in have)


def ema_block(closed, nr: dict, path: str) -> dict:
    """{"emas": {"9": {value, slope_pct, close_vs_pct, above}, …}, "trend", "slope_sessions"} on CLOSED daily bars."""
    from chart_maps.golden_cross_tab import SLOPE_SESSIONS, slope_pct
    closes = [float(x) for x in closed["close"].tolist()] if closed is not None and len(closed) else []
    last = closes[-1] if closes else None
    emas: dict = {}
    for span in EMA_SPANS_DAILY:
        ser = ema_series(closes, span)
        v = ser[-1] if ser else None
        sl = slope_pct(ser, len(ser) - 1, SLOPE_SESSIONS) if ser else None
        e = {"value": None if v is None else round(v, 4),
             "slope_pct": None if sl is None else round(sl, 4),
             "close_vs_pct": None if (v is None or last is None or v <= 0) else round((last / v - 1.0) * 100.0, 2),
             "above": None if (v is None or last is None) else bool(last > v)}
        if v is None:
            for f in ("value", "slope_pct", "close_vs_pct", "above"):
                nr[f"{path}.emas.{span}.{f}"] = EMA_TOO_SHORT
        elif sl is None:
            nr[f"{path}.emas.{span}.slope_pct"] = SLOPE_NONE
        emas[str(span)] = e
    words = trend_words({k: e["value"] for k, e in emas.items()})
    if words is None:
        nr[f"{path}.trend"] = TREND_NONE
    return {"emas": emas, "trend": words, "slope_sessions": SLOPE_SESSIONS, "computed_by": "mcp"}


# ── weekly ────────────────────────────────────────────────────────────────────────────────────────────────────────
def weekly_frame(closed):
    from chart_maps.ema_frames import resample_ohlcv
    if closed is None or len(closed) == 0:
        return None
    return resample_ohlcv(closed, "weekly")


def _week_row(ts, row) -> dict:
    return {"week_end": ts.date().isoformat() if hasattr(ts, "date") else str(ts)[:10],
            "open": _f(row["open"]), "high": _f(row["high"]), "low": _f(row["low"]), "close": _f(row["close"]),
            "volume": _f(row.get("volume"))}


def weekly_rows(closed, today: date) -> list:
    """Every weekly bar of the closed daily frame, oldest first; the forming one carries `developing: True` and
    `sessions_so_far` (`ema_frames.is_forming`: its end date is today or later)."""
    from datetime import timedelta
    from chart_maps.ema_frames import is_forming
    wk = weekly_frame(closed)
    if wk is None:
        return []
    days = [stored_day(ts) for ts in closed.index]
    out = []
    for ts, row in wk.iterrows():
        r = _week_row(ts, row)
        if is_forming(ts, today):
            end = ts.date()
            n = sum(1 for d in days if d is not None and end - timedelta(days=7) < d <= end)
            r.update(developing=True, sessions_so_far=int(n))
        out.append(r)
    return out


def weekly_block(closed, today: date, nr: dict, path: str) -> dict:
    """{"completed": {…bar, ema9, ema21, close_vs_*, trend} | None, "developing": {…bar, developing, sessions_so_far} |
    None}. EMAs and their words come ONLY from completed weeks."""
    from chart_maps.ema_frames import ema_values
    rows = weekly_rows(closed, today)
    done = [r for r in rows if not r.get("developing")]
    dev = next((r for r in rows if r.get("developing")), None)
    out = {"completed": None, "developing": dev, "computed_by": "mcp"}
    if dev is None:
        nr[f"{path}.developing"] = "no week is forming in the closed bars"
    if not done:
        nr[f"{path}.completed"] = "no completed week in the closed bars"
        return out
    comp = dict(done[-1])
    closes = [r["close"] for r in done]
    vals = {}
    for span in EMA_SPANS_WEEKLY:
        ser = ema_values(closes, span=span, min_periods=span)
        v = ser[-1] if ser else None
        vals[str(span)] = v
        comp[f"ema{span}"] = v
        comp[f"close_vs_ema{span}_pct"] = (None if v is None or not v or comp["close"] is None
                                          else round((comp["close"] / v - 1.0) * 100.0, 2))
        if v is None:
            nr[f"{path}.completed.ema{span}"] = EMA_TOO_SHORT
            nr[f"{path}.completed.close_vs_ema{span}_pct"] = EMA_TOO_SHORT
    comp["trend"] = trend_words(vals)
    if comp["trend"] is None:
        nr[f"{path}.completed.trend"] = TREND_NONE
    out["completed"] = comp
    return out


# ── returns on a common last date ─────────────────────────────────────────────────────────────────────────────────
def returns_on_common_date(frames: dict) -> dict:
    """{"common_last_date", "returns": {label: {sym: pct | None}}} — every frame cut to the EARLIEST last closed day
    among them, then `sepa.dual_momentum._return_pct` over its LOOKBACKS. `frames` = {name: closed df}; a None frame
    is skipped (its returns are None)."""
    from sepa.dual_momentum import LOOKBACKS, _return_pct
    lasts = [last_day(df) for df in frames.values() if df is not None and len(df)]
    lasts = [d for d in lasts if d is not None]
    if not lasts:
        return {"common_last_date": None, "returns": {}, "lookbacks": dict(LOOKBACKS)}
    common = min(lasts)
    cut = {k: (cut_through(df, common) if df is not None and len(df) else None) for k, df in frames.items()}
    out = {}
    for label, n in LOOKBACKS.items():
        out[label] = {k: (_return_pct(df, n) if df is not None and len(df) else None) for k, df in cut.items()}
    return {"common_last_date": common.isoformat(), "returns": out, "lookbacks": dict(LOOKBACKS)}


# ── liquidity ─────────────────────────────────────────────────────────────────────────────────────────────────────
def liquidity(closed, nr: dict, path: str) -> dict:
    """`sepa.adr.liquidity_check` on CLOSED bars. Its short-history answer (`liquid: False, avg 0`) is served as
    `liquid: null`, "insufficient history" — never "illiquid"."""
    from sepa.adr import liquidity_check
    res = liquidity_check(closed) if closed is not None else {"reason": INSUFFICIENT_HISTORY}
    if res.get("reason") == INSUFFICIENT_HISTORY:
        for f in ("liquid", "avg_dollar_vol", "avg_shares"):
            nr[f"{path}.{f}"] = INSUFFICIENT_HISTORY
        return {"liquid": None, "avg_dollar_vol": None, "avg_shares": None, "reason": INSUFFICIENT_HISTORY,
                "bars_n": 0 if closed is None else int(len(closed))}
    return {"liquid": bool(res.get("liquid")), "avg_dollar_vol": res.get("avg_dollar_vol"),
            "avg_shares": res.get("avg_shares"), "reason": res.get("reason"), "bars_n": int(len(closed))}


__all__ = ["closed_split", "load_meta", "load_split", "last_closed_bar", "stored_day", "close_epoch", "bar_row",
           "ema_block", "weekly_block", "weekly_rows", "returns_on_common_date", "liquidity", "cut_through",
           "BASIS_AFTER_CLOSE", "BASIS_NOT_PROVABLE", "NOT_PROVABLE_REASON", "BAD_HISTORY_REASON", "NO_HISTORY_REASON"]
