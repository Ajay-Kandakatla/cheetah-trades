"""SPY / QQQ in the page header (2026-12-28, relayed by Dot): the server half. Display only.

Ajay: "show live QQQ and SPY quote and daily 9/21/50 EMA values visibly in the global header".

TWO THINGS LIVE HERE, AND NEITHER IS READ BY A RULE, GATE, ALERT, LANE OR ORDER.

1. `PrintBook`: two more keys on the `quote.update` frames of SPY and QQQ, and of no other symbol. A frame's `ts` is the
   server's merge time and the 15 s day-frame poller re-publishes an old price with a new one, so the page cannot tell from
   today's nine keys WHEN a price traded or whether it was a regular-hours trade.
     trade_ts   the provider's own trade time (ms) of the price in the frame, or None when it has none
     print      {"class", "prev_close"}, or None without a trade time. `prev_close` is a prior close that a day frame of the
                print's own ET day delivered; a stored one from another day is never repeated here.
   The class is STRICTER than `orderflow.tape.print_kind`, which is called and not changed: Form T is `extended`, and a
   print without conditions is `unknown` (print_kind reads both as regular).

2. `seed`: GET /market/index-ema. The completed EMA 9 / 21 / 50 from the stored closed daily bars, the session clocks and
   two existing limits by name. One read of the price store; it cannot fetch and cannot write. The page adds today's step
   to `last` itself (`lib/ema.emaStep`), always from the completed value.

Same engine as the index strip (`ema_overlay.from_closes` on the stored closes as they are), so header == strip to the
digit when their dates agree. Stdlib at import (`live_feed` reads SYMBOLS); every engine is imported where it is used.
Docs: docs/sepa/header_index_quotes_2026_12_28.md.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime
from datetime import time as dtime
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from supply_demand.index_zones import INDEXES

log = logging.getLogger(__name__)

ET = ZoneInfo("America/New_York")
SYMBOLS = frozenset(INDEXES)
FORM_T = 12                                 # orderflow/tape.py KEPT_DESPITE_FLAGS: "Form T/Extended Hours"
LIVE_SOURCE = "massive_ws"                  # live_feed._handle's own source tag: the one path with a real trade time
CLASSES = ("regular", "extended", "other", "unknown")
TONES = ("ema9", "ema21", "ema50")
CALENDAR_UNKNOWN = "calendar_unknown"

BAD_CLOSE = "a stored close is not a number"
NOT_CONSECUTIVE = "the stored days are not consecutive sessions"
UNREAD = "the stored history could not be read"


# ── the two stream keys ──────────────────────────────────────────────────────────────────────────────────────────
def _positive(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def print_class(conds) -> str:
    """"regular" | "extended" | "other" | "unknown" for one print's Massive sale conditions."""
    if not isinstance(conds, list) or not conds or any(type(c) is not int for c in conds):
        return "unknown"
    from orderflow.tape import AUCTION_KINDS, print_kind
    kind = print_kind(conds)
    if kind != "regular" and kind not in AUCTION_KINDS:
        return "other"
    return "extended" if FORM_T in conds else "regular"


class PrintBook:
    """The last dated print and the last day frame's prior close, per index symbol. Process memory only."""

    def __init__(self) -> None:
        self._prints: dict[str, tuple] = {}      # SYM -> (trade_ts ms, class, ET day of the trade)
        self._prior: dict[str, tuple] = {}       # SYM -> (prior close, ET day the day frame arrived)

    def note(self, symbol: str, payload: dict, conds, now: float) -> None:
        """One `QuoteCache.update` payload. A price replaces what is held, or clears it when it carries no trade time."""
        if symbol not in SYMBOLS:
            return
        if "price" in payload:
            self._prints.pop(symbol, None)       # first: a fault below must never leave an old time beside a new price
            t = payload.get("trade_ts")
            if payload["price"] is not None and payload.get("source") == LIVE_SOURCE and _positive(t):
                self._prints[symbol] = (int(t), print_class(conds), datetime.fromtimestamp(t / 1000.0, ET).date())
        elif _positive(payload.get("prev_close")):
            self._prior[symbol] = (payload["prev_close"], datetime.fromtimestamp(now, ET).date())

    def keys(self, symbol: str) -> dict:
        """{"trade_ts", "print"} for the frame; {} for every symbol but SPY / QQQ."""
        if symbol not in SYMBOLS:
            return {}
        held = self._prints.get(symbol)
        if held is None:
            return {"trade_ts": None, "print": None}
        trade_ts, cls, day = held
        prior, prior_day = self._prior.get(symbol, (None, None))
        return {"trade_ts": trade_ts, "print": {"class": cls, "prev_close": prior if prior_day == day else None}}


# ── the seed ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def _at(day: date, t: dtime) -> datetime:
    return datetime.combine(day, t, tzinfo=ET)


def session_rows(now: datetime) -> tuple[list[dict], Optional[str]]:
    """(the previous, current and next session's clocks, None | "calendar_unknown"). Current = the newest market day on or
    before today in ET. A session the holiday table does not cover, or whose previous one it does not, is left out."""
    from catalysts.medical.reaction import is_market_day, next_market_day, prev_market_day
    from chart_maps.gajjala.alerts import _closes
    from daytrading.data import ET_RTH_OPEN
    from overnight.session import et_now, session_for
    from sepa.short_term.bars import calendar_years

    today = et_now(now).date()
    cur = today if is_market_day(today) else prev_market_day(today)
    years = set(calendar_years())
    rows, reason = [], None
    for day in (prev_market_day(cur), cur, next_market_day(cur)):
        prev = prev_market_day(day)
        night = session_for(_at(day, dtime(0, 0)))
        if day.year not in years or prev.year not in years or not night["open"]:
            reason = CALENDAR_UNKNOWN
            continue
        close, ext_close = _closes(day)
        rows.append({"date": day.isoformat(), "prev": prev.isoformat(),
                     "overnight_open_ms": _ms(night["opens_at"]), "overnight_close_ms": _ms(night["closes_at"]),
                     "open_ms": _ms(_at(day, ET_RTH_OPEN)), "close_ms": _ms(_at(day, close)),
                     "ext_close_ms": _ms(_at(day, ext_close))})
    return rows, reason


def _no_row(reason: str) -> dict:
    return {"ok": False, "reason": reason, "as_of": None, "close": None, "prev_as_of": None, "prev_close": None,
            "bars": 0, "dates": [], "closes": [], "curves": []}


def _consecutive(days: list) -> bool:
    from catalysts.medical.reaction import is_market_day, prev_market_day
    ds = [date.fromisoformat(d) for d in days]
    return all(is_market_day(d) for d in ds) and all(prev_market_day(b) == a for a, b in zip(ds, ds[1:]))


def row_for(sym: str, meta: Optional[dict]) -> dict:
    """One symbol's completed read off `bars.load`'s {frame, cached_at}: the last closed day, and the last
    `WINDOW_FAST + 1` closes and curve values. The averages run over the stored closes as they are, like the strip's;
    the served closes are the strip's cents."""
    from chart_maps import ema_overlay
    from rotation.tracker import WINDOW_FAST
    from sepa.short_term import bars
    from supply_demand.index_ema import _cents, _day

    split = bars.closed(meta)
    df = split["closed"]
    if df is None or not len(df):
        return _no_row(split["reason"])
    raw = df["close"].tolist()
    n = len(raw)
    start = max(0, n - (WINDOW_FAST + 1))
    if any(_cents(c) is None for c in raw):
        return _no_row(BAD_CLOSE)
    dates = [_day(ts) for ts in df.index[start:]]
    if not _consecutive(dates):
        return _no_row(NOT_CONSECUTIVE)
    closes = [_cents(c) for c in raw[start:]]
    curves = [{"tone": c["tone"], "values": c["values"], "last": c["last"]}
              for c in ema_overlay.from_closes(raw, start, n, tones=TONES)]
    return {"ok": True, "reason": None, "as_of": dates[-1], "close": closes[-1],
            "prev_as_of": dates[-2] if len(dates) > 1 else None, "prev_close": closes[-2] if len(closes) > 1 else None,
            "bars": n, "dates": dates, "closes": closes, "curves": curves}


def _limits() -> dict:
    from chart_maps.drop10_tab import PREV_CLOSE_TOL_PCT
    from supply_demand.bounce_room import STALE_PRINT_SEC
    return {"stale_print_sec": STALE_PRINT_SEC, "prev_close_tol_pct": PREV_CLOSE_TOL_PCT}


def seed(now: Optional[datetime] = None, *, reader: Optional[Callable] = None) -> dict:
    """The /market/index-ema payload. `reader` = `bars.load`'s shape (tests). Never raises: a part that cannot be read
    says so in its own `reason`."""
    from overnight.session import et_now
    at = et_now(now)
    out = {"server_ms": _ms(at), "stale_print_sec": None, "prev_close_tol_pct": None,
           "calendar_reason": CALENDAR_UNKNOWN, "sessions": [], "rows": {s: _no_row(UNREAD) for s in INDEXES}}
    try:
        out.update(_limits())
        out["sessions"], out["calendar_reason"] = session_rows(at)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("index_header: session clocks unread: %s", exc)
    try:
        if reader is None:
            from sepa.short_term import bars
            reader = bars.load
        metas = reader(INDEXES) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("index_header: stored history unread: %s", exc)
        return out
    for sym in INDEXES:
        try:
            out["rows"][sym] = row_for(sym, metas.get(sym))
        except Exception as exc:                                # noqa: BLE001
            log.warning("index_header: %s unread: %s", sym, exc)
    return out


__all__ = ["SYMBOLS", "FORM_T", "CLASSES", "PrintBook", "print_class", "session_rows", "row_for", "seed"]
