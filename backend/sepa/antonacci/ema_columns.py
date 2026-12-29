"""Antonacci "Top 10 to watch": the two columns Daily EMA 9 and Daily EMA 21 (2026-12-28). Display only.

The numbers are added AFTER the list is built and ordered, from the closed daily frames the board's memo already holds:
the same bars the row's own close, buy level and stop stand on (split-adjusted, dividends not counted). This module takes
frames, never a symbol list: it asks no store and no provider for anything, and changes no row, rank, tag or card.

A number is shown only when it can stand beside the row's close: the last bar is the list's session (`momentum.R_STALE`),
the last close is the row's close (`short_term.charts.CLOSE_TOL`), every close is a price, and the shared split check
finds no problem in the bars. Anything else is None with its reason. "Splits not proven" alone is not a finding: the row
says it, and its close, buy level and stop stand on the same bars.
"""
from __future__ import annotations

import logging
import math
from typing import Any, Callable, Mapping, Optional

from sepa.antonacci import channel as C
from sepa.antonacci import momentum as M

log = logging.getLogger("sepa.antonacci.ema_columns")

KEY = "ema_daily"
R_BARS_CHANGED, R_SHORT, R_ERROR = "bars_changed", "short", "error"
NO_FRAME_TEXT = "no daily bars on file"
BAD_CLOSE_TEXT = "a daily close is missing"
STALE_TEXT = "bars stop at {last}, the list is as of {session}"
SHORT_TEXT = "needs {need} daily bars, {n} on file"
ERROR_TEXT = "could not be read"


def _out(as_of: Optional[str] = None, bars: int = 0, *, pair: Optional[Mapping] = None, reason: Optional[str] = None,
         text: Optional[str] = None) -> dict:
    p = pair or {}
    return {"as_of": as_of, "bars": bars, "basis": C.BASIS_PRICE, "ema9": p.get("ema9"), "ema21": p.get("ema21"),
            "reason": reason, "text": text}


def _price(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def read(frame: Any, *, session: Any, close: Any, split: Optional[Mapping]) -> dict:
    """{as_of, bars, basis, ema9, ema21, reason, text} of one listed name, first match wins. `frame` = its closed daily
    bars, `session` = the list's session, `close` = the row's served close, `split` = the shared judge's split check."""
    from chart_maps.ema_last import last_pair
    from chart_maps.gajjala.bars import EMA_TONES
    from sepa import eligibility as E
    from sepa.antonacci.candidates import _mmdd
    from sepa.short_term import charts as SCH
    from sepa.short_term import filters as F
    if frame is None or len(frame) == 0:
        return _out(reason=M.R_NO_FRAME, text=NO_FRAME_TEXT)
    closes = [_price(x) for x in frame["close"].tolist()]
    last, n = C._day(frame.index[-1]).isoformat(), len(closes)
    if any(c is None for c in closes):
        return _out(last, n, reason=M.R_BAD_CLOSE, text=BAD_CLOSE_TEXT)
    want = None if session is None else C._day(session).isoformat()
    if last != want:
        return _out(last, n, reason=M.R_STALE,
                    text=STALE_TEXT.format(last=_mmdd(last), session=_mmdd(want) if want else "no known session"))
    row_close = _price(close)
    if row_close is None or abs(closes[-1] - row_close) > SCH.CLOSE_TOL:
        return _out(last, n, reason=R_BARS_CHANGED, text=SCH.BARS_CHANGED)
    sp = split if isinstance(split, Mapping) else {}
    if sp.get("known") is not True or sp.get("blocks") is not False or sp.get("possible"):
        return _out(last, n, reason=E.SPLIT, text=sp.get("text") or F.SPLIT_TEXT)
    pair = last_pair(closes)
    need = [period for tone, _label, period in EMA_TONES if pair.get(tone) is None]
    if need:
        return _out(last, n, pair=pair, reason=R_SHORT,
                    text=SHORT_TEXT.format(need=" and ".join(str(p) for p in need), n=n))
    return _out(last, n, pair=pair)


def attach(block: Any, frames: Mapping[str, Any], *, session: Any, split_of: Callable[[str], Optional[Mapping]]) -> Any:
    """A COPY of the served Top 10 block with `KEY` on every row; nothing else changes and the input is not touched.
    Never raises: a fault on one row is that row's own reason."""
    rows = block.get("rows") if isinstance(block, Mapping) else None
    if not isinstance(rows, list):
        return block
    out = []
    for r in rows:
        try:
            sym = r["symbol"]
            got = read(frames.get(sym), session=session, close=r.get("close"), split=split_of(sym))
        except Exception as exc:                                         # noqa: BLE001 — one row never sinks the list
            log.warning("antonacci: daily EMA of one row not read: %s", type(exc).__name__)
            got = _out(reason=R_ERROR, text=ERROR_TEXT)
        out.append({**r, KEY: got} if isinstance(r, Mapping) else r)
    return {**block, "rows": out}


__all__ = ["KEY", "read", "attach"]
