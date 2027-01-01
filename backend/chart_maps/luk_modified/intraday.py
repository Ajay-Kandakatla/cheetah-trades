"""The owner's intraday check: the ND states on completed 1-minute and 5-minute bars of at most 20 names, asked for by hand.

It uses the market-wide intraday scan's loader, frames and worker bound (`patterns.intraday`) and adds no source of its own.
The gap limit is the DAILY one on both frames and nothing was tested on these frames, which the label says.
"""
from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

from . import formula as F
from . import scan as SC
from . import states as S
from . import store as ST

log = logging.getLogger("chart_maps.luk_modified")
ET = ZoneInfo("America/New_York")
LABEL = "intraday thresholds not validated"
MAX_SYMBOLS = 20                                                      # spec §1
VARIANT = "ND"
NO_BARS, NOT_READ = "no completed bars", "bars could not be read"
SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}")


def symbols_of(body) -> list:
    """The names of a request, once each. ValueError (with the words to show) on anything else."""
    asked = body.get("symbols") if isinstance(body, dict) else None
    if not isinstance(asked, list) or not asked:
        raise ValueError("symbols must be a list")
    if len(asked) > MAX_SYMBOLS:
        raise ValueError(f"at most {MAX_SYMBOLS} symbols a call")
    got = [s.strip().upper() if isinstance(s, str) else "" for s in asked]
    if not all(SYMBOL.fullmatch(s) for s in got):
        raise ValueError("a symbol is not valid")
    return list(dict.fromkeys(got))


def _row(symbol: str, **k) -> dict:
    return {"symbol": symbol, "frame_1m": None, "frame_5m": None, "bar_as_of": None, "frame_1m_as_of": None, "volume_ratio": None,
            "invalidation": None, **k}


def _stamp(t: str) -> str:
    return datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=ET).isoformat()


def _frame(f, tau):
    """(the read, the state word) of one frame's completed bars: None = read and in no state, "unknown" = too few bars to say.
    A frame with an unreadable close raises."""
    o, h, l, c, v = (np.array([math.nan if x is None else x for x in k], dtype=np.float64) for k in (f.o, f.h, f.l, f.c, f.v))  # noqa: E741
    r = S.read_run(S.Bars(list(f.t), o, h, l, c, v), tau)
    name = S.state_names(S.conditions(r.st, VARIANT))[-1]
    return r, None if name == S.NO_STATE else name


def row_of(symbol: str, frames, tau) -> dict:
    """The bar time, the volume ratio and the level come from the 5-minute frame; the 1-minute one gives its state and its time
    (no such frame: unknown)."""
    five, one = (frames.by.get(tf) for tf in ("5m", "1m"))
    out = _row(symbol)
    if five is None or not len(five):
        return {**out, "unavailable": NO_BARS}
    r, state = _frame(five, tau)
    side, last = S.side_of(state or ""), len(five) - 1
    out.update(frame_5m=state, frame_1m=S.NOT_KNOWN, bar_as_of=_stamp(five.t[-1]), volume_ratio=S.num(F.volume_recovery(r.bars.v)[-1], 4),
               invalidation=S.level_at(r, side, last) if side else None)
    if one is not None and len(one):
        out.update(frame_1m=_frame(one, tau)[1], frame_1m_as_of=_stamp(one.t[-1]))
    return out


def read_symbol(symbol: str, session, now, *, tau) -> dict:
    from catalysts.medical.reaction import prev_market_day
    from chart_maps.gajjala import bars
    from daytrading import data
    from patterns.intraday import RULES
    from sepa.symbols import for_massive
    try:
        load = lambda day: data.load_intraday(for_massive(symbol), day, include_premarket=True, include_afterhours=True)  # noqa: E731
        data.clear_fetch_failed()
        today = load(session)
        if today is None or today.empty:
            return _row(symbol, unavailable=NOT_READ if data.last_fetch_failed() else NO_BARS)
        rules = tuple(x for x in RULES if x[0] in ("5m", "1m"))       # 5m first: the frame that must have a bar
        frames = bars.build_frames(symbol, session, now, load(prev_market_day(session)), today, rules=rules)
        return _row(symbol, unavailable=NO_BARS) if frames is None else row_of(symbol, frames, tau)
    except Exception as exc:                                          # noqa: BLE001 - one name never ends the call
        log.warning("luk_modified intraday: %s not read: %s", symbol, type(exc).__name__)
        return _row(symbol, unavailable=NOT_READ)


def check(symbols: list) -> dict:
    """{label, rows}. Without the study's limit nothing is read and nothing is requested."""
    from patterns import intraday as I
    tau, _ = ST.tau()
    if tau is None:
        return {"label": LABEL, "rows": [_row(s, unavailable=SC.NO_TAU) for s in symbols]}
    now = datetime.now(timezone.utc)
    reader = lambda s, session, at: read_symbol(s, session, at, tau=tau)                       # noqa: E731
    return {"label": LABEL, "rows": [r for batch in I.batches(symbols, I.session_for(now), now, reader=reader) for r in batch]}
