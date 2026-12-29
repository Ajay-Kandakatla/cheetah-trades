"""EMA 9 / 21 / 50 as a DISPLAY-ONLY overlay on the chart tiles (2026-12-28).

Ajay: "I like how he is looking for clustering 9ema, 21 ema and 50 ema. going up or going down... Can you add all three
of these please in my charts."

The curves ride their OWN tile key, `ema_overlay`, and hold only the tones that chart's `curves` lack. They are never
written into `tile["curves"]`, a stored document or anything an engine, gate, alert or MCP tool reads: engines read
`curves` by tone, and a 50 there would reach them. A surface draws the overlay only when it opts in.

Two ways in, one rule (a chart's 50 reads exactly the closes its own 9 and 21 read):
  * `attach`          the FULL frame is in hand (board, Support, daily tiles) -> `board._ma_series` + `board._ma_join`.
  * `attach_minutes`  only a STORED tile of today's bars is in hand -> the prior sessions come from the minute cache and
                      the result is PROVED against the tile's own stored 21 before anything is served.
`from_closes` is for an engine frame already in hand.

Each curve = {tone, label, values, last}: `values` are rounded for drawing, `last` is the number to print, read off the
full-precision average by `ema_last`, the one rounding rule the tables use too.

No signal, no slope word, no threshold on price. Warm-up is a gap, never a guess; nothing is ever filled.
"""
from __future__ import annotations

import logging
import math
import threading
from collections import OrderedDict
from datetime import date
from typing import Callable, Optional

log = logging.getLogger("chart_maps.ema_overlay")

KEY, CONTEXT_KEY = "ema_overlay", "ema_context"
SPECS: tuple[tuple[str, str, int, str], ...] = (            # board.MA_SPECS-shaped; order 9, 21, 50
    ("ema9",  "9 EMA",  9,  "ema"),
    ("ema21", "21 EMA", 21, "ema"),
    ("ema50", "50 EMA", 50, "ema"),
)
CHECK_TONE = "ema21"        # the stored curve a rebuilt series is proved against
SELF_CHECK_TOL_PCT = 0.02   # display-integrity check, NOT a trading threshold: the rebuilt 21 must equal the stored 21
GG_PRIOR_SESSIONS = 1       # gajjala/bars.py docstring: the previous session + today
SF_PRIOR_SESSIONS = 0       # chart_maps/stockfessor/run.py _read_step: build_frames(raw_prev=None)
MEMO_MAX = 512              # prior-close lists held in memory
SIG_DIGITS, MIN_DECIMALS = 5, 2     # rounding of the DRAWN values: at most 0.005% off, far under a pixel. Never a number


# ── which tiles open with all three on ───────────────────────────────────────────────────────────────────────────
_ROSTERS: dict = {"sets": None}


def _index_roster() -> set:
    from chart_maps.luk.constants import LUK_INDEX_SYMBOLS
    from supply_demand.index_zones import INDEXES
    return set(INDEXES) | set(LUK_INDEX_SYMBOLS)


def _sector_roster() -> set:
    from rotation.tracker import SECTOR_ETF
    from supply_demand.sectors import SECTORS
    return set(SECTOR_ETF.values()) | {s["etf"] for s in SECTORS if s.get("etf")}


def _rosters() -> tuple:
    """(index set, sector set), read lazily BY NAME off the app's own four lists. Memoised once both read; a list that
    fails to import counts as empty for this call and is tried again on the next."""
    held = _ROSTERS["sets"]
    if held is not None:
        return held
    sets, ok = [], True
    for read in (_index_roster, _sector_roster):
        try:
            sets.append(frozenset(str(s).strip().upper() for s in read()))
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: roster unavailable: %s", exc)
            sets.append(frozenset())
            ok = False
    out = (sets[0], sets[1])
    if ok:
        _ROSTERS["sets"] = out
    return out


def context_of(symbol) -> Optional[str]:
    """"index" | "sector" | None — whether this ticker is on one of the app's own index / sector fund lists."""
    sym = str(symbol or "").strip().upper()
    if not sym:
        return None
    index, sector = _rosters()
    return "index" if sym in index else "sector" if sym in sector else None


# ── the served values ────────────────────────────────────────────────────────────────────────────────────────────
def _served(v) -> Optional[float]:
    """Five significant digits, never fewer than two decimals. None / NaN / inf -> None."""
    from chart_maps.board import _num
    f = _num(v)
    if f is None or f == 0:
        return f
    return round(f, max(MIN_DECIMALS, SIG_DIGITS - 1 - math.floor(math.log10(abs(f)))))


def _curve(tone: str, label: str, full: list) -> dict:
    """One served curve off its FULL-PRECISION values: `values` to draw, `last` to print."""
    from chart_maps.ema_last import last_number
    return {"tone": tone, "label": label, "values": [_served(v) for v in full], "last": last_number(full)}


def _tones(tile: dict) -> set:
    return {(c or {}).get("tone") for c in (tile.get("curves") or [])}


# ── a full frame in hand ─────────────────────────────────────────────────────────────────────────────────────────
def attach(tile, df, *, stamp=None) -> None:
    """The trio tones `tile["curves"]` lacks, on `tile[KEY]`, computed on the FULL frame handed in and joined to the
    drawn bars by stamp (`board._ma_series` / `_ma_join`, the 9 EMA's own engine).

    `_ma_join` appends into the dict it is given, so it gets a SCRATCH dict: `tile["curves"]` is never touched. KEY is
    set only when a curve has a value, CONTEXT_KEY with it. Already set -> return. Never raises."""
    try:
        if KEY in tile:
            return
        bars = tile.get("bars") or []
        if not bars or df is None:
            return
        have = _tones(tile)
        todo = tuple(s for s in SPECS if s[0] not in have)
        if not todo:
            return
        from chart_maps import board
        ser = board._ma_series(df, stamp=stamp, specs=todo)
        if not ser:
            return
        scratch: dict = {"bars": bars, "curves": []}
        board._ma_join(scratch, bars, ser, todo)
        curves = [_curve(c["tone"], c["label"], c["values"]) for c in scratch["curves"]]
        if curves:
            context = context_of(tile.get("symbol"))
            tile[KEY] = curves
            tile[CONTEXT_KEY] = context
    except Exception as exc:                                        # noqa: BLE001
        log.debug("ema overlay: attach failed: %s", exc)


# ── an engine frame in hand ──────────────────────────────────────────────────────────────────────────────────────
def from_closes(closes, start, stop, *, label="50 EMA", tones=("ema50",)) -> list:
    """[{tone, label, values, last}] over `closes[start:stop]`: `orderflow.signals.ema` over ALL the closes given, the first
    `period - 1` masked to None. A tone with no value in the slice is left out. Any close that is not a finite number
    -> [] (the average would silently carry the old value across it). `label` names every tone asked for."""
    import pandas as pd
    from chart_maps.board import _num
    from orderflow.signals import ema
    vals = [_num(c) for c in closes]
    if not vals or any(v is None for v in vals):
        return []
    ser = pd.Series(vals, dtype=float)
    out = []
    for tone, _label, period, _kind in SPECS:
        if tone not in tones or len(vals) < period:
            continue
        col = ema(ser, period).tolist()
        warm = period - 1
        col[:warm] = [None] * warm
        cut = col[start:stop]
        if any(v is not None for v in cut):
            out.append(_curve(tone, label, cut))
    return out


# ── a stored tile of today's bars ────────────────────────────────────────────────────────────────────────────────
_READ_FIELDS = ("ts_utc", "open", "high", "low", "close", "session")
_MEMO: "OrderedDict[tuple, tuple]" = OrderedDict()
_MEMO_LOCK = threading.Lock()


def _reset_for_tests() -> None:
    _ROSTERS["sets"] = None
    with _MEMO_LOCK:
        _MEMO.clear()


def read_minutes(symbols, days) -> Optional[dict]:
    """{(SYMBOL, "YYYY-MM-DD"): df} — the ONE real reader: one find on the minute cache, asked in Massive's spelling
    (`symbols.for_massive`) and keyed by the symbol the caller passed. No fetch, no provider, no write. A day with no
    bars on file is simply absent; None when the store cannot be reached."""
    import pandas as pd
    from daytrading import data as dt_data
    from sepa.symbols import for_massive
    by_massive: dict = {}
    for s in symbols:
        sym = str(s).strip().upper()
        by_massive.setdefault(for_massive(sym).upper(), set()).add(sym)
    want = sorted({str(d) for d in days})
    if not by_massive or not want:
        return {}
    coll = dt_data._get_mongo_coll()
    if coll is None:
        return None
    fields = {"_id": 0, "symbol": 1, "date": 1, **{f"bars.{f}": 1 for f in _READ_FIELDS}}
    out: dict = {}
    for doc in coll.find({"symbol": {"$in": sorted(by_massive)}, "date": {"$in": want}}, fields):
        try:
            df = pd.DataFrame(doc.get("bars") or [])
            if df.empty or "ts_utc" not in df.columns:
                continue
            df["ts_utc"] = pd.to_datetime(df["ts_utc"])
            df = df.set_index("ts_utc")
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: minute day unreadable: %s", exc)
            continue
        for sym in by_massive.get(str(doc.get("symbol") or "").upper(), ()):
            out[(sym, str(doc.get("date")))] = df
    return out


def _prior_closes(sym: str, tf: str, days: tuple, held: dict) -> Optional[list]:
    """The prior sessions' `tf` closes, oldest first, or None when a session is missing.

    A day missing at the OLD end is a new listing. A day missing inside, or the newest, is a hole: the cache cannot say
    whether that session had no trades, and the 21 alone can forget it while the 50 has not."""
    import pandas as pd
    from chart_maps.gajjala.bars import RULE_OF
    from daytrading import data as dt_data
    from supply_demand.timeframes import resample_ohlcv
    parts = []
    for iso in days:
        df = held.get((sym, iso))
        df = dt_data._filter_sessions(df, True, True) if df is not None else None
        if df is None or not len(df):
            if parts:
                return None
            continue
        parts.append(df)
    if not parts:
        return None
    raw = pd.concat(parts).sort_index()
    raw = raw[~raw.index.duplicated(keep="last")]                   # gajjala.bars.build_frames' own rule
    res = resample_ohlcv(raw, RULE_OF[tf])
    return None if res is None or res.empty else res["close"].astype(float).tolist()


def _proved(closes: list, start: int, stored: list) -> bool:
    """The 21 rebuilt from `closes` equals the tile's stored 21 on every bar where that one has a value (at least one).
    A wrong session count, a hole or a tile cut in mid-session fails here."""
    import pandas as pd
    from chart_maps.board import _num
    from orderflow.signals import ema
    period = next(p for tone, _l, p, _k in SPECS if tone == CHECK_TONE)
    rebuilt = ema(pd.Series(closes, dtype=float), period).tolist()[start:]
    if len(rebuilt) != len(stored):
        return False
    pairs = [(r, _num(s)) for r, s in zip(rebuilt, stored) if _num(s) is not None]
    return bool(pairs) and all(s != 0 and abs(r / s - 1) * 100 <= SELF_CHECK_TOL_PCT for r, s in pairs)


def attach_minutes(pairs, *, prior_sessions, reader: Optional[Callable], labels: Optional[dict] = None) -> int:
    """`pairs` = [(tile, tf)], STORED tiles holding today's bars: the missing trio tones on `tile[KEY]`. Returns how
    many tiles got one. `labels` = {tone: label} for a surface with its own words.

    `reader(symbols, days)` is REQUIRED (`read_minutes` in production); None is allowed only with `prior_sessions=0`.
    It is called at most ONCE for all the pairs; a raise or a None ends the whole call, with no second try.
    Any "no" leaves that tile exactly as it was. Never raises."""
    try:
        return _attach_minutes(list(pairs), int(prior_sessions), reader, labels or {})
    except Exception as exc:                                        # noqa: BLE001
        log.debug("ema overlay: minute attach failed: %s", exc)
        return 0


def _attach_minutes(pairs: list, prior_sessions: int, reader, labels: dict) -> int:
    from chart_maps.gajjala.bars import RULE_OF
    from chart_maps.gajjala.context import history_window
    if prior_sessions > 0 and reader is None:
        return 0
    windows: dict = {}
    jobs = []                                                       # (tile, tf, SYM, prior days oldest first)
    for tile, tf in pairs:
        try:
            sym = str(tile.get("symbol") or "").strip().upper()
            bars = tile.get("bars") or []
            if KEY in tile or not bars or tf not in RULE_OF or CHECK_TONE not in _tones(tile):
                continue
            if prior_sessions > 0 and not sym:
                continue
            day = date.fromisoformat(str(bars[-1]["t"])[:10])
            if day not in windows:
                windows[day] = tuple(str(d) for d in history_window(day, prior_sessions))
            jobs.append((tile, tf, sym, windows[day]))
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: stored tile unreadable: %s", exc)

    prior: dict = {}
    with _MEMO_LOCK:
        for _tile, tf, sym, days in jobs:
            key = (sym, tf, days)
            if key in _MEMO:
                _MEMO.move_to_end(key)
                prior[key] = _MEMO[key]
    cold = {(sym, tf, days) for _t, tf, sym, days in jobs if days} - set(prior)
    if cold:
        held = reader(sorted({k[0] for k in cold}), sorted({d for k in cold for d in k[2]}))
        if held is None:
            return 0
        for key in cold:
            try:
                closes = _prior_closes(*key, held)
            except Exception as exc:                                # noqa: BLE001
                log.debug("ema overlay: prior closes %s failed: %s", key[0], exc)
                continue
            if closes is not None:
                prior[key] = tuple(closes)
        with _MEMO_LOCK:
            for key in cold & set(prior):                           # a day that is missing is never remembered
                _MEMO[key] = prior[key]
            while len(_MEMO) > MEMO_MAX:
                _MEMO.popitem(last=False)

    done = 0
    for tile, tf, sym, days in jobs:
        try:
            before = prior.get((sym, tf, days)) if days else ()
            if before is None:
                continue
            closes = list(before) + [float(b["c"]) for b in tile["bars"]]
            stored = next(c for c in tile["curves"] if (c or {}).get("tone") == CHECK_TONE)
            if not _proved(closes, len(before), stored.get("values") or []):
                continue
            have = _tones(tile)
            curves = []
            for tone, label, _period, _kind in SPECS:
                if tone not in have:
                    curves += from_closes(closes, len(before), len(closes), label=labels.get(tone) or label,
                                          tones=(tone,))
            if curves:
                tile[KEY] = curves
                done += 1
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: stored tile %s failed: %s", sym, exc)
    return done
