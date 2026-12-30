"""One ranked name's charts, read when its row is opened. STORED BARS ONLY: the daily chart from the list's own doc, the
intraday ones from the minute cache, else from the stored Gajjala read. No provider, no write, never raises.

"None stored" and "could not be read" are two answers: every reader returns (state, value) with state ok / none /
unreadable, and each frame says which one it was."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Optional, Tuple

from daily_gainers import constants as C
from daily_gainers import serve as SV
from daily_gainers import session as SS
from daily_gainers import store

log = logging.getLogger("daily_gainers.chart")

OK, NONE, UNREADABLE = "ok", "none", "unreadable"
DAILY = "1D"
BAD_SYMBOL, NOT_LISTED = "bad_symbol", "not_listed"
CLOSED_TEXT = {BAD_SYMBOL: "Unknown symbol.", NOT_LISTED: "Not ranked on the stored list.", SV.OFF: SV.OFF_TEXT,
               SV.OWNER_ONLY: SV.OWNER_ONLY_TEXT, SV.ERROR: "The chart could not be read."}
NO_BARS_TEXT = {NONE: "No stored {bars} bars for {symbol} on {day}.",
                UNREADABLE: "The {bars} bars for {symbol} could not be read."}
NO_SESSION_TEXT = {NONE: "No stored intraday bars for {day}.", UNREADABLE: "The intraday bars could not be read."}
PRICES = ("open", "high", "low", "close")


# ── the stored readers ───────────────────────────────────────────────────────────────────────────────────────────
def read_day(symbol: str, day: date) -> Tuple[str, object]:
    """One stored day of 1-minute bars: (state, frame). `_mongo_get_day` answers None for "nothing stored" and for a fault
    alike, so the doc's presence is asked for first."""
    from daytrading import data as DD
    from sepa.symbols import for_massive
    sym = for_massive(symbol)
    try:
        coll = DD._get_mongo_coll()
        if coll is None:
            return UNREADABLE, None
        if coll.find_one({"symbol": sym.upper(), "date": day.isoformat()}, {"_id": 1}) is None:
            return NONE, None
        df = DD._mongo_get_day(sym, day)
        return (UNREADABLE, None) if df is None else (OK, df)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: minute read failed: %s", type(exc).__name__)
        return UNREADABLE, None


def read_gg(symbol: str, session: date) -> Tuple[str, Optional[dict]]:
    """The stored Gajjala read of that session: (state, doc). Its keys spell a class share with a dash (scanner.py)."""
    from chart_maps.gajjala import store as GS
    from sepa.symbols import for_yahoo
    try:
        coll = GS.default().coll(GS.READS)
        if coll is None:
            return UNREADABLE, None
        doc = coll.find_one({"_id": GS.key(session, for_yahoo(symbol))}, {"symbol": 1, "tile": 1})
        if doc is None:
            return NONE, None
        return (OK, doc) if isinstance(doc.get("tile"), dict) else (UNREADABLE, None)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: Gajjala read failed: %s", type(exc).__name__)
        return UNREADABLE, None


def read_minutes(symbols, days):
    """The EMA overlay's own reader of the prior session: one find on the minute cache."""
    from chart_maps import ema_overlay as EO
    return EO.read_minutes(symbols, days)


def profile_block(df, **kw) -> Optional[dict]:
    from daily_gainers import profile
    return profile.block(df, **kw)


@dataclass
class Readers:
    """What the chart reads with. Tests hand in their own."""
    day: Callable = read_day
    gg: Callable = read_gg
    minutes: Callable = read_minutes
    profile: Callable = profile_block


# ── frames ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _minutes_of(rule: str) -> int:
    import pandas as pd
    return int(pd.Timedelta(rule).total_seconds() // 60)


def _bar_words(tf: str) -> str:
    return "daily" if tf == DAILY else f"{_minutes_of(dict(C.FRAMES)[tf])}-minute"


def _tile(symbol: str, bars=(), curves=(), vol_avg=None) -> dict:
    return {"symbol": symbol, "href": "", "bars": list(bars), "bands": [], "lines": [], "markers": [], "stats": [],
            "why": "", "curves": list(curves), "vol_avg": vol_avg}


def _frame(symbol: str, session: date, tf: str, state: str, tile: Optional[dict] = None, *, axis=None,
           source: str = "") -> dict:
    tile = tile if tile is not None else _tile(symbol)
    tile.setdefault("ema_overlay", [])
    empty = None if state == OK else NO_BARS_TEXT[state].format(bars=_bar_words(tf), symbol=symbol, day=SV.mmdd(session))
    return {"tf": tf, "label": C.FRAME_LABELS[tf], "state": state, "tile": tile, "axis": axis,
            "source_text": source if state == OK else "", "stale": False, "empty_text": empty, "ema_cross": None,
            "uptrend": None, "held": None, "ema_blink": None, "ema_tail": None}


def _closes(bars: list) -> list:
    """The bars' stamps (each bar's CLOSE, ET) as naive UTC, the minute cache's clock."""
    import pandas as pd
    return [pd.Timestamp(b["t"]).tz_localize("America/New_York").tz_convert("UTC").tz_localize(None) for b in bars]


def _vwap(raw, session: date):
    """The session's running VWAP over `raw` (bar START, naive UTC, `session` tags), or None when it is off."""
    from catalysts.medical import reaction as RX
    from chart_maps.gajjala_watch import vwap as VW
    sets = VW.sessions()
    if not sets:
        return None
    cut = datetime.combine(session, RX.rth_close_time(session), tzinfo=RX.ET)
    return VW.minute_vwap(raw, session.isoformat(), sessions=sets, rth_close=cut)


def _drawn(symbol: str, session: date, tiles: dict, vw, rd: Readers, axis_bars: list, source: str) -> dict:
    """{tf: frame} of the tiles that hold bars: the VWAP curve, the missing EMAs and the 04:00 axis added."""
    from chart_maps import ema_overlay as EO
    from chart_maps.gajjala_watch import build as WB
    from chart_maps.gajjala_watch import vwap as VW
    rules, tiles = dict(C.FRAMES), {tf: t for tf, t in tiles.items() if t["bars"]}
    end = WB.axis_end(session, axis_bars)
    for tf, tile in tiles.items():
        values = VW.frame_values(vw, _closes(tile["bars"]), rules[tf])
        if any(v is not None for v in values):
            tile["curves"].append({"tone": "vwap", "label": "VWAP", "values": values})
    EO.attach_minutes([(t, tf) for tf, t in tiles.items()], prior_sessions=EO.GG_PRIOR_SESSIONS, reader=rd.minutes)
    return {tf: _frame(symbol, session, tf, OK, tile, source=source.format(bars=_bar_words(tf)),
                       axis=WB.axis(session, _minutes_of(rules[tf]), tile["bars"], end)) for tf, tile in tiles.items()}


def _profile(df, session: date, minutes: int, rd: Readers) -> Optional[dict]:
    """The session profile over `df` (bar START, naive UTC): 09:30 ET to the last stored bar, after-hours included."""
    import pandas as pd
    from daytrading.data import ET_RTH_OPEN
    et = df.index.tz_localize("UTC").tz_convert("America/New_York")
    start = pd.Timestamp(datetime.combine(session, ET_RTH_OPEN)).tz_localize("America/New_York")
    keep = (et >= start) & (et.date == session)
    if not keep.any():
        return None
    last = et[keep][-1] + pd.Timedelta(minutes=minutes)
    return rd.profile(df[keep], timeframe=f"{minutes}m",
                      label=f"{minutes}-minute bars, {start:%m-%d %H:%M} to {last:%H:%M} ET",
                      from_text=f"{start:%Y-%m-%d %H:%M}", to_text=f"{last:%Y-%m-%d %H:%M}", as_of=session.isoformat(),
                      method_text=C.METHOD_INTRADAY.format(n=minutes))


def _from_minutes(symbol: str, session: date, prev: date, raw, rd: Readers) -> Tuple[dict, object, int]:
    """Path A, stored 1-minute bars: ({tf: frame}, the bars for the profile, their minutes)."""
    from chart_maps.gajjala import bars as GB
    from daytrading import data as DD
    today = DD._filter_sessions(raw, True, True)
    before = rd.day(symbol, prev)[1]
    if before is not None:
        before = DD._filter_sessions(before, True, True)
    fr = GB.build_frames(symbol, session, SS.due_at(session), before, today, rules=C.FRAMES)
    if fr is None:
        return {}, None, 1
    tiles = {}
    for tf, _rule in C.FRAMES:
        p = GB.tile_payload(fr, tf)
        tiles[tf] = _tile(symbol, p["bars"], p["curves"], p["vol_avg"])
    frames = _drawn(symbol, session, tiles, _vwap(today, session), rd, tiles["1m"]["bars"], "Stored 1-minute bars")
    return frames, today, 1


def _from_gg(symbol: str, session: date, doc: dict, rd: Readers) -> Tuple[dict, object, int]:
    """Path B, the stored Gajjala read: its 5- and 15-minute bars; VWAP and the profile from the 5-minute ones."""
    import pandas as pd
    from chart_maps.gajjala import tab as GT
    from chart_maps.support import _SESSION_FLAG
    tiles = {}
    for tf in ("5m", "15m"):
        got = GT._tile_frame(doc, tf, None)
        tiles[tf] = _tile(symbol, got["bars"], got["curves"], got["vol_avg"])
    bars, n = tiles["5m"]["bars"], _minutes_of(dict(C.FRAMES)["5m"])
    df = None
    if bars:
        tag = {flag: name for name, flag in _SESSION_FLAG.items()}
        df = pd.DataFrame([[b["o"], b["h"], b["l"], b["c"], b["v"], tag.get(b.get("s"), "rth")] for b in bars],
                          columns=[*PRICES, "volume", "session"],
                          index=pd.DatetimeIndex(_closes(bars)) - pd.Timedelta(minutes=n))
    frames = _drawn(symbol, session, tiles, _vwap(df, session), rd, bars, "Stored {bars} bars")
    return frames, df, n


def _intraday(symbol: str, session: date, prev: date, rd: Readers) -> dict:
    """{"frames": {tf: frame}, "profile", "profile_text", "vwap_text"}: minutes first, else the Gajjala read, else none."""
    frames, df, n, by = {}, None, 1, ""
    minutes_state, raw = rd.day(symbol, session)
    if minutes_state == OK:
        try:
            frames, df, n = _from_minutes(symbol, session, prev, raw, rd)
            minutes_state = OK if frames else NONE
        except Exception as exc:                                # noqa: BLE001
            log.warning("daily gainers: stored minutes failed: %s", type(exc).__name__)
            minutes_state, frames, df = UNREADABLE, {}, None
    other = minutes_state                                       # what a 5- or 15-minute frame without bars says
    if not frames:
        gg_state, doc = rd.gg(symbol, session)
        if gg_state == OK:
            try:
                frames, df, n = _from_gg(symbol, session, doc, rd)
                by = ", built from 5-minute bars"
            except Exception as exc:                            # noqa: BLE001
                log.warning("daily gainers: the stored Gajjala read failed: %s", type(exc).__name__)
                gg_state, frames, df = UNREADABLE, {}, None
        other = UNREADABLE if UNREADABLE in (minutes_state, gg_state) else NONE
    out = {"frames": {}, "profile": None, "profile_text": None, "vwap_text": None}
    for tf, _rule in C.FRAMES:
        missing = minutes_state if tf == "1m" and minutes_state != OK else (NONE if other == OK else other)
        out["frames"][tf] = frames.get(tf) or _frame(symbol, session, tf, missing)
    if any(c.get("tone") == "vwap" for f in frames.values() for c in f["tile"]["curves"]):
        from chart_maps.gajjala_watch import vwap as VW
        out["vwap_text"] = VW.legend_label() + by
    state = NONE if other == OK else other
    if df is not None:
        try:
            out["profile"] = _profile(df, session, n, rd)
        except Exception as exc:                                # noqa: BLE001
            log.warning("daily gainers: the session profile failed: %s", type(exc).__name__)
            state = UNREADABLE
    if out["profile"] is None:
        out["profile_text"] = NO_SESSION_TEXT[state].format(day=SV.mmdd(session))
    return out


def _daily(symbol: str, session: date, db) -> dict:
    """The daily chart saved with the list: the very bars its blocks and its profile were computed from."""
    ok, tile = store.tile(db, session.isoformat(), symbol)
    if not ok:
        return _frame(symbol, session, DAILY, UNREADABLE)
    if not tile or not tile.get("bars"):
        return _frame(symbol, session, DAILY, NONE)
    return _frame(symbol, session, DAILY, OK, dict(tile, vol_avg=None),
                  source=f"Daily bars stored with this list, {SV.mmdd(tile['bars'][-1]['t'])} is the last")


# ── the answer ───────────────────────────────────────────────────────────────────────────────────────────────────
def closed(state: str, symbol: Optional[str]) -> dict:
    return {"state": state, "symbol": symbol, "text": CLOSED_TEXT[state]}


def _chart(symbol: str, now: datetime, db, rd: Readers) -> dict:
    db = db if db is not None else store.default_db()
    ok, doc = store.newest(db, SS.last_completed(now))          # the doc the list serves
    if not ok:
        return closed(SV.ERROR, symbol)
    row = next((r for r in (doc or {}).get("rows") or [] if r["symbol"] == symbol), None)
    if row is None:
        return closed(NOT_LISTED, symbol)
    iso, session, prev = doc["session"], SS.day_of(doc["session"]), SS.day_of(doc["prev_session"])
    day, blocks, daily = SV.mmdd(iso), row["blocks"], row["profile_daily"]
    intra = _intraday(symbol, session, prev, rd)
    return {"state": OK, "symbol": symbol, "session": iso, "live": False,
            "as_of_text": f"Stored bars for {day}. Not live.", "vwap_text": intra["vwap_text"],
            "frames": [*(intra["frames"][tf] for tf, _rule in C.FRAMES), _daily(symbol, session, db)],
            "profiles": {"session": intra["profile"], "session_text": intra["profile_text"], "daily": daily,
                         "daily_text": SV.profile_line(None, blocks) if daily is None else None},
            "blocks": dict(blocks, heading=f"Order blocks: price ranges from past daily bars, read at the {day} close",
                           note=None if blocks["state"] == "ok" else SV.zone_line(blocks, iso)["text"],      # never the bare day
                           items=[dict(b, status_text=SV.block_status_text(b, iso)) for b in blocks["items"]])}


def chart(symbol, now: datetime, *, db=None, rd: Optional[Readers] = None) -> dict:
    """The charts of one RANKED name of the list served at `now`. Anything else reads nothing beyond that list."""
    from chart_maps.gajjala.store import broker_symbol
    sym = broker_symbol(symbol)
    if sym is None:
        return closed(BAD_SYMBOL, None)
    try:
        return _chart(sym, now, db, rd or Readers())
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: the chart failed: %s", type(exc).__name__)
        return closed(SV.ERROR, sym)
