"""🔌 `get_breakout_history(symbol, cursor="")` — the ticker Breakouts tab, read-only (spec mcp-ctx 2026-12-24 §2.5).

The UI path is `BreakoutHistoryModal.tsx` → `GET /sepa/breakout/{symbol}/history` → `sepa/breakout.py
history_for_symbol`, which calls `prices.load_prices` (it can FETCH and write). This reader runs the SAME pure
functions — `volume.analyze`, `volume.breakout_points`, `volume.emerging_breakout`, `base_count.count_bases`,
`climax_distribution.detect` — on the SAME stored bars, read through `prices.cached_frame_meta` (`bars_ro.load_meta`),
so its numbers equal the tab's, the last bar included even when it is partial (rule 6 says so beside it, never cuts it).

The daily series is not returned (`get_ticker_context` `daily_bars` serves it). Breakouts are newest first and page
by value: the cursor holds the date of the last served marker and the doc's `cached_at`; a re-stamped doc →
`cursor_expired`. A pure reader: no envelope, no lock, no log.

2026-12-29, the open profile (HTTP with no login): `climax_distribution` serves OPEN_CLIMAX_KEYS only, so its advice-like
sentence (`note`: "watch for …", "sell into strength") is left out. The reads themselves stay (HIS CALL).
"""
from __future__ import annotations

from datetime import datetime, timezone


TOOL = "get_breakout_history"
INSTITUTIONAL_NOTE = "'institutional' is a volume-pattern label, not ownership data"
PIVOT_REASON = "the tab stores no pivot for past breakouts; only the emerging one has it"
PARTIAL_NOTE = "the last bar was stored before that day's close; the read can change"
EXPIRED_TEXT = "the price history was re-stamped since the first page; start again without a cursor"
NO_EMERGING_REASON = "nothing is setting up a breakout now"
NO_CLIMAX_REASON = "the climax read failed on these bars"
OPEN_CLIMAX_KEYS = ("is_distribution", "in_climax", "read", "climax_gain_pct", "up_day_ratio", "up_day_dominant",
                    "severity", "late_stage", "tells")


def _result(status: str, *, data=None, coverage=None, freshness=None, source=None, notes=None, null_reasons=None,
            error=None) -> dict:
    return {"status": status, "data": data, "coverage": coverage, "freshness": freshness, "source": source,
            "notes": list(notes or []), "null_reasons": dict(null_reasons or {}), "error": error}


def _symbol(args: dict) -> str:
    from mcp_rs import tools as T
    return T._check_symbol(args.get("symbol", T._MISSING))


def compute(df) -> dict:
    """The tab's fields on one frame — `history_for_symbol`'s body minus the series (same calls, same order)."""
    from sepa import volume
    window = df.iloc[-volume.BREAKOUT_COUNT_LOOKBACK:]
    vol = volume.analyze(df) or {}
    try:
        from sepa import base_count, climax_distribution
        bc = base_count.count_bases(df)
        climax = climax_distribution.detect(df, bc)
    except Exception:                                               # noqa: BLE001 — the tab's own soft-fail
        climax = None
    return {"last_close": round(float(df["close"].iloc[-1]), 4), "breakout_count": vol.get("breakout_count"),
            "window_bars": int(len(window)), "avg_vol_50": vol.get("avg_vol_50"),
            "breakouts": volume.breakout_points(df), "emerging": volume.emerging_breakout(df),
            "climax_distribution": climax}


def _climax(c):
    """The climax read as computed; in the open profile without its sentence (OPEN_CLIMAX_KEYS)."""
    from mcp_rs import tools as T
    if not isinstance(c, dict) or T.profile() != T.PROFILE_OPEN:
        return c
    return {k: v for k, v in c.items() if k in OPEN_CLIMAX_KEYS}


def _row(b: dict) -> dict:
    fp = b.get("footprint") if isinstance(b.get("footprint"), dict) else None
    return {"date": b.get("date"), "close": b.get("close"), "volume": b.get("volume"), "vol_ratio": b.get("vol_ratio"),
            "footprint": fp, "accumulation_score": (fp or {}).get("strength"), "pivot": None}


def read(rdb, now: datetime, args: dict) -> dict:
    """The `get_breakout_history` reader (frozen interface §6). `rdb` is unused: bars come through the preset
    `prices` handle (§3.1)."""
    from mcp_rs import bars_ro as BR
    from mcp_rs import envelope as E
    from mcp_rs import paging as PG
    args = args if isinstance(args, dict) else {}
    sym = _symbol(args)
    cursor = args.get("cursor") or ""
    if not isinstance(cursor, str):
        from mcp_rs import tools as T
        raise T.BadArgument("bad_type", "cursor must be a string")
    filters = {"symbol": sym}
    body = PG.decode(TOOL, filters, cursor) if cursor else None
    source = {"collection": "price_cache", "symbol": sym, "engine": "sepa.volume (the Breakouts tab's functions)"}
    meta, why = BR.load_meta(sym)
    if meta is None:
        return _result("no_data", data=None, source=source, notes=[E.NO_DATA_NOTE], null_reasons={"data": why})
    df, cached_at = meta["frame"], meta.get("cached_at")
    if BR.is_bad_cached_at(cached_at):
        return _result("no_data", data=None, source=source, notes=[E.NO_DATA_NOTE],
                       null_reasons={"data": BR.BAD_HISTORY_REASON})
    if body is not None and body.get("cached_at") != cached_at:
        raise PG.CursorError("cursor_expired", EXPIRED_TEXT)
    sp = BR.closed_split(df, cached_at)
    res = compute(df)
    nr: dict = {}
    notes = [INSTITUTIONAL_NOTE]
    rows = [_row(b) for b in reversed(res["breakouts"] or [])]       # newest first
    total = len(rows)
    if body is not None:
        before = body.get("before")
        rows = [r for r in rows if isinstance(r.get("date"), str) and isinstance(before, str) and r["date"] < before]
    em = res["emerging"] if isinstance(res["emerging"], dict) else {"emerging": False}
    latest = {k: em.get(k) for k in ("emerging", "pivot_price", "distance_to_high_pct", "cmf", "up_down_vol_ratio",
                                     "pocket_pivot", "hands", "strength")}
    if not em.get("emerging"):
        for k in latest:
            if k != "emerging":
                nr[f"latest_emerging.{k}"] = NO_EMERGING_REASON
    partial = sp.get("partial")
    last_day = BR.stored_day(df.index[-1])
    head = {"breakout_count": res["breakout_count"], "window_bars": res["window_bars"],
            "avg_vol_50": res["avg_vol_50"], "last_close": res["last_close"], "latest_emerging": latest,
            "climax_distribution": _climax(res["climax_distribution"]),
            "bars_through": last_day.isoformat() if last_day else None,
            "last_bar_partial": partial is not None,
            "partial_as_of": partial.get("partial_as_of") if partial else None,
            "cached_at": BR.iso_epoch(cached_at)}
    if res["climax_distribution"] is None:
        nr["climax_distribution"] = NO_CLIMAX_REASON
    if partial is not None:
        notes.append(PARTIAL_NOTE)
    else:
        nr["partial_as_of"] = "the last bar passed the closed-bar rule"
    if rows or total:
        nr["breakouts[].pivot"] = PIVOT_REASON

    def make(page_rows: list) -> dict:
        return E.scrub(dict(head, breakouts=page_rows, page=PG.page_block(len(page_rows), len(page_rows), total,
                                                                            True, "x" * 400)))

    n = PG.fit(rows, make, len(rows)) if rows else 0
    page_rows = rows[:n]
    has_more = n < len(rows)
    nxt = None
    if has_more:
        nxt = PG.encode(TOOL, filters, {"before": page_rows[-1]["date"], "cached_at": cached_at})
    data = dict(head, breakouts=page_rows,
                page=PG.page_block(n, n, total, has_more, nxt))
    status = "ok" if total else "empty"
    freshness = {"cached_at": BR.iso_epoch(cached_at), "bars_through": head["bars_through"],
                 "last_bar_partial": head["last_bar_partial"], "closed_basis": sp.get("closed_basis"),
                 "response_at": now.astimezone(timezone.utc).isoformat() if isinstance(now, datetime) else None}
    return _result(status, data=data, source=source, freshness=freshness, notes=notes, null_reasons=nr,
                   coverage={"window_bars": res["window_bars"], "breakouts_n": total})


__all__ = ["TOOL", "read", "compute", "INSTITUTIONAL_NOTE", "PIVOT_REASON", "PARTIAL_NOTE",
           "OPEN_CLIMAX_KEYS"]
