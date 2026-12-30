"""Common Watch: the one daily chart builder, and the few words and dates the four swing adapters share (review build,
2026-12-26).

Ajay asked for "max five cards per strategy ... chart frames/labels". Minervini and Antonacci keep their own chart
routes. BNF and Chart Patterns draw no chart on their tabs today, so they get this one: cached daily bars, the strategy's
OWN lines only (his 12-25 rule), nothing else. Read-only: no fetch, no write, no level of its own. Today's unfinished bar
is never drawn. Heavy modules are imported inside the functions."""
from datetime import date, datetime
import math
from typing import Any, Callable, Dict, List, Optional, Sequence
from urllib.parse import quote

FRAME_DAILY, FRAME_DAILY_LABEL = "1D", "Daily"
NO_BARS = "no daily bars on file"
NOT_LISTED = "not on the list now"
NO_STABLE_ID = "a stored pivot date"        # printed after "Still needed:". The strategy stored none: never derived here


# ── numbers, dates, words ────────────────────────────────────────────────────────────────────────────────────────
def num(x: Any) -> Optional[float]:
    """A finite float or None. A bool is not a number."""
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def day(x: Any) -> Optional[date]:
    """A calendar day from a date or an ISO string; None when it is not one."""
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(str(x)[:10])
    except (TypeError, ValueError):
        return None


def iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def mmdd(x: Any) -> str:
    d = day(x)
    return d.strftime("%m-%d") if d else "unknown day"


def close_iso(x: Any) -> Optional[str]:
    """The ET moment that day's regular session closed (13:00 on a half day): the `as_of` of a daily-bar row."""
    from catalysts.medical import reaction as RX
    d = day(x)
    return datetime.combine(d, RX.rth_close_time(d), tzinfo=RX.ET).isoformat() if d else None


def et_iso(x: Any) -> Optional[str]:
    from catalysts.medical import reaction as RX
    at = RX.as_et(x)
    return at.isoformat(timespec="seconds") if at else None


def px(x: Any) -> str:
    """The house price print (`chart_maps.gajjala.tab._px`), never a second one."""
    from chart_maps.gajjala import tab as GT
    return GT._px(x)


def risk_pct(trigger: Any, stop: Any) -> Optional[float]:
    """(trigger - stop) / trigger in percent, one decimal. None unless the stop is under the trigger."""
    t, s = num(trigger), num(stop)
    return round((t - s) / t * 100, 1) if t is not None and s is not None and 0 < s < t else None


def deal_of(symbol: str, now: datetime, doc: dict) -> dict:
    """The shared deal answer (`sepa.deal_status`) as a row carries it."""
    from sepa import deal_status as DS
    d = DS.deal_status(symbol, now, doc=doc)
    return {"status": d["status"], "text": d["text"], "checked_on": d.get("reviewed_on")}


def deal_blocks(deal: Optional[dict]) -> bool:
    """A known pending or completed target: the Deal fold, whatever its chart looks like."""
    from sepa import deal_status as DS
    return (deal or {}).get("status") in (DS.PENDING_TARGET, DS.COMPLETED)


def deals_mtime() -> Optional[int]:
    from sepa import deal_status as DS
    try:
        return DS.DEALS_PATH.stat().st_mtime_ns
    except OSError:
        return None


def fresh_rows(rows: Sequence[dict]) -> List[dict]:
    """Copies, one list deep: the core may mark a served row, the held RAW never changes."""
    return [{k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in r.items()}
            for r in rows]


# ── the chart ────────────────────────────────────────────────────────────────────────────────────────────────────
def chart_url(source: str, symbol: str, setup: Optional[str] = None) -> str:
    from common_watch import constants as CC
    url = CC.CHART_PATH.format(source=source, symbol=quote(str(symbol), safe=""))
    return f"{url}?setup={quote(setup, safe='')}" if setup else url


def line(price: Any, word: str, tone: str) -> Optional[dict]:
    p = num(price)
    if p is None or p <= 0:
        return None
    text = px(p)
    return {"price": p, "label": f"{word} {text}", "tone": tone, "text": text}


def daily_tile(symbol: str, *, now: datetime, lines: Sequence[Optional[dict]], markers: Sequence[dict] = (),
               sma_n: Optional[int] = None, first_day: Optional[str] = None,
               frames_fn: Optional[Callable] = None, ranges_fn: Optional[Callable] = None) -> Dict[str, Any]:
    """{"tile": CmTile, "as_of": iso, "n": bars} or {"tile": None, "reason"}. Closed cached daily bars only.

    2026-12-28: the tile also carries the daily 9 / 21 / 50 EMA of the whole cached frame on `ema_overlay`, beside `curves`
    (the strategy's own lines, unchanged). The page draws them only when asked.
    2026-12-30: `ranges_fn` (`sepa.daily_range.blocks`) adds the ATR9 / ADR9 block. None = no read and no key.

    `lines` / `markers` = the strategy's own, handed in. `sma_n` = BNF's own average (`bnf_dip.SMA_N`, the only one there
    is an engine for; another length is refused). `first_day` widens the window back to the pattern's first low."""
    from chart_maps import bnf_dip as BD
    from chart_maps import board as BB
    from chart_maps import ema_overlay as EO
    from chart_maps import oversold_tab as OT
    from supply_demand import key_levels as KL
    if sma_n is not None and sma_n != BD.SMA_N:
        raise ValueError(f"no engine for a {sma_n}-day average")
    df = ((frames_fn or OT._frames_source)([symbol]) or {}).get(symbol)
    good = OT.clean_frame(KL.closed_frame(df, KL.levels_session(now))) if df is not None else None
    if good is None:
        return {"tile": None, "as_of": None, "n": 0, "reason": NO_BARS}
    frame = BD.prep(good)                                    # sorted, one row a day; its `sma` = the 25-day average
    days = [t.date() for t in KL._norm_index(frame)]
    n, d0 = BB.BARS_DEFAULT, day(first_day)
    if d0 is not None:
        n = max(n, sum(d >= d0 for d in days))
    sma = {d.isoformat(): num(v) for d, v in zip(days, frame["sma"].tolist())}
    bars = [{**b, "v": num(b["v"]) or 0.0} for b in BB._frame_to_bars(frame.tail(n))
            if all(num(b[k]) is not None for k in "ohlc")]
    if not bars:
        return {"tile": None, "as_of": None, "n": 0, "reason": NO_BARS}
    curves = [] if sma_n is None else [{"tone": "meanrev", "label": f"{sma_n}-day average",
                                        "values": [None if sma.get(b["t"]) is None else round(sma[b["t"]], 4)
                                                   for b in bars]}]
    tile = {"symbol": symbol, "href": "", "bars": bars, "bands": [], "lines": [x for x in lines if x],
            "markers": [dict(m) for m in markers if m.get("date")], "stats": [], "why": "", "curves": curves}
    EO.attach(tile, frame)
    if ranges_fn is not None:
        from sepa import daily_range as DR
        DR.attach_payload(tile, now, blocks_fn=ranges_fn)
    return {"tile": tile, "as_of": bars[-1]["t"], "n": len(bars)}


def body(source: str, symbol: Any, setup: Optional[str], *, state: str, got: Optional[dict] = None,
         reason: Optional[str] = None) -> dict:
    """The chart route's answer for a daily chart. `payload` = the tile itself."""
    got = got or {}
    return {"state": state, "source": source, "symbol": symbol, "setup": setup, "kind": "daily", "frame": FRAME_DAILY,
            "frame_label": FRAME_DAILY_LABEL, "as_of": got.get("as_of"), "reason": reason or got.get("reason"),
            "payload": got.get("tile")}


def clean_symbol(symbol: Any) -> Optional[str]:
    from chart_maps.gajjala import store as GS
    return GS.broker_symbol(symbol)
