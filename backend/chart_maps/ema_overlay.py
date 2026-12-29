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

What the key says: present = this module TRIED, and a tone it could not compute is left out (`[]` when none came out), so
the page can say so. Absent = nobody tried (no bars, no stored 21, an unknown frame, a dead store, a fault): no words.

Each curve = {tone, label, values, last}: `values` are rounded for drawing, `last` is the number to print, read off the
full-precision average by `ema_last`, the one rounding rule the tables use too.

No signal, no slope word, no threshold on price. Warm-up is a gap, never a guess; nothing is ever filled.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from collections import OrderedDict
from datetime import date
from typing import Callable, Optional

log = logging.getLogger("chart_maps.ema_overlay")

KEY = "ema_overlay"
SPECS: tuple[tuple[str, str, int, str], ...] = (            # board.MA_SPECS-shaped; order 9, 21, 50
    ("ema9",  "9 EMA",  9,  "ema"),
    ("ema21", "21 EMA", 21, "ema"),
    ("ema50", "50 EMA", 50, "ema"),
)
CHECK_TONE = "ema21"        # the stored curve a rebuilt series is proved against
SELF_CHECK_TOL_PCT = 0.02   # display-integrity check, NOT a trading threshold: the rebuilt 21 must equal the stored 21
GG_PRIOR_SESSIONS = 1       # gajjala/bars.py docstring: the previous session + today
SF_PRIOR_SESSIONS = 0       # chart_maps/stockfessor/run.py _read_step: build_frames(raw_prev=None)
MEMO_MAX = 1024             # prior-close lists held in memory: 522 keys for the Gajjala family, the rest for Luk cards
SIG_DIGITS, MIN_DECIMALS = 5, 2     # rounding of the DRAWN values: at most 0.005% off, far under a pixel. Never a number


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

    `_ma_join` appends into the dict it is given, so it gets a SCRATCH dict: `tile["curves"]` is never touched. A tone
    with no value is left out; `[]` when none has one. A close of the frame that is not a finite number -> `[]`, the rule
    of `from_closes` and the Antonacci chart: an average is never carried across a hole. Nothing missing, no bars or no
    readable frame -> no key. Already set -> return. Never raises."""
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
        if "close" in df.columns and any(board._num(c) is None for c in df["close"].tolist()):
            tile[KEY] = []
            return
        ser = board._ma_series(df, stamp=stamp, specs=todo)
        if not ser:
            return
        scratch: dict = {"bars": bars, "curves": []}
        board._ma_join(scratch, bars, ser, todo)
        tile[KEY] = [_curve(c["tone"], c["label"], c["values"]) for c in scratch["curves"]]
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
# {key: until} — prior days not on file, or on file (then in _MEMO too) and not proved by any tile: asked for again after it
_MISSING: "OrderedDict[tuple, float]" = OrderedDict()
_MEMO_LOCK = threading.Lock()
_clock = time.monotonic


def _reset_for_tests() -> None:
    with _MEMO_LOCK:
        _MEMO.clear()
        _MISSING.clear()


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
    """`pairs` = [(tile, tf)], STORED tiles of today's bars (a wide tile may lead with a prior session's tail): the
    missing trio tones on `tile[KEY]`. Returns how many tiles got a curve. `labels` = {tone: label} for a surface with
    its own words.

    `prior_sessions` = the count the tile's OWN stored 9 and 21 were built with, never more: a prior session the stored 21
    does not cover cannot be proved, so nothing is ever drawn from it.

    `reader(symbols, days)` is REQUIRED (`read_minutes` in production); None is allowed only when no prior session is
    needed. It is called at most ONCE for all the pairs; a raise or a None ends the whole call, with no second try. A
    prior day that is not on file, or whose bars no tile could prove (a day read while half written), is remembered for
    `tvc_bars.HIST_TTL_SEC` and then read again, so a polling page does not ask every time.
    Tried and not provable -> `[]`; everything else that fails leaves the tile exactly as it was. Never raises."""
    try:
        return _attach_minutes(list(pairs), int(prior_sessions), reader, labels or {})
    except Exception as exc:                                        # noqa: BLE001
        log.debug("ema overlay: minute attach failed: %s", exc)
        return 0


def _prior_lists(keys: set, reader) -> Optional[tuple]:
    """({key: closes}, {keys that raised}) for the (SYM, tf, days) asked: memo, then ONE read for the rest and for the ones
    whose `_MISSING` hold ran out. A key in neither has no prior day on file. None = the store did not answer (nothing is
    remembered)."""
    prior, faults, cold = {}, set(), set()
    now = _clock()
    with _MEMO_LOCK:
        for key in keys:
            until = _MISSING.get(key)
            if until is not None and until <= now:
                cold.add(key)
            elif key in _MEMO:
                _MEMO.move_to_end(key)
                prior[key] = _MEMO[key]
            elif until is None:
                cold.add(key)
    if not cold:
        return prior, faults
    held = reader(sorted({k[0] for k in cold}), sorted({d for k in cold for d in k[2]}))
    if held is None:
        return None
    from chart_maps.tvc_bars import HIST_TTL_SEC
    missing = []
    for key in cold:
        try:
            closes = _prior_closes(*key, held)
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: prior closes %s failed: %s", key[0], exc)
            faults.add(key)
            continue
        if closes is None:
            missing.append(key)
        else:
            prior[key] = tuple(closes)
    with _MEMO_LOCK:
        for key in cold & set(prior):
            _MEMO[key] = prior[key]
            _MISSING.pop(key, None)
        for key in missing:
            _MEMO.pop(key, None)
            _MISSING[key] = now + HIST_TTL_SEC
            _MISSING.move_to_end(key)
        _trim()
    return prior, faults


def _trim() -> None:
    """Both memos back to MEMO_MAX, oldest out first. The caller holds the lock."""
    for held_keys in (_MEMO, _MISSING):
        while len(held_keys) > MEMO_MAX:
            held_keys.popitem(last=False)


def _hold_unproved(keys: set) -> None:
    """Remembered prior closes that no tile of this call could prove: read again after `HIST_TTL_SEC`, never kept for the
    life of the process. A running hold is not extended."""
    from chart_maps.tvc_bars import HIST_TTL_SEC
    until = _clock() + HIST_TTL_SEC
    with _MEMO_LOCK:
        for key in keys & set(_MEMO):
            _MISSING.setdefault(key, until)
        _trim()


def _attach_minutes(pairs: list, prior_sessions: int, reader, labels: dict) -> int:
    from chart_maps.gajjala.bars import RULE_OF
    from chart_maps.gajjala.context import history_window
    if prior_sessions > 0 and reader is None:
        return 0
    windows: dict = {}
    jobs = []                                                       # (tile, tones wanted, tail, (SYM, tf, prior days))
    for tile, tf in pairs:
        try:
            sym = str(tile.get("symbol") or "").strip().upper()
            bars, have = tile.get("bars") or [], _tones(tile)
            todo = [s for s in SPECS if s[0] not in have]
            if KEY in tile or not bars or tf not in RULE_OF or CHECK_TONE not in have or not todo:
                continue
            if prior_sessions > 0 and not sym:
                continue
            iso = str(bars[-1]["t"])[:10]
            day = date.fromisoformat(iso)
            tail = next(i for i, b in enumerate(bars) if str(b["t"])[:10] == iso)
            if day not in windows:                                  # the prior sessions, oldest first
                windows[day] = tuple(str(d) for d in history_window(day, prior_sessions)) if prior_sessions > 0 else ()
            jobs.append((tile, todo, tail, (sym, tf, windows[day])))
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: stored tile unreadable: %s", exc)

    got = _prior_lists({job[3] for job in jobs if job[3][2]}, reader)
    if got is None:
        return 0
    prior, faults = got

    done, proved, unproved = 0, set(), set()
    for tile, todo, tail, key in jobs:
        try:
            if key in faults:
                continue
            before = prior.get(key) if key[2] else ()
            if before is None or tail > len(before):
                unproved.add(key)
                tile[KEY] = []
                continue
            closes = list(before) + [float(b["c"]) for b in tile["bars"][tail:]]
            start = len(before) - tail
            stored = next(c for c in tile["curves"] if (c or {}).get("tone") == CHECK_TONE)
            if not _proved(closes, start, stored.get("values") or []):
                unproved.add(key)
                tile[KEY] = []
                continue
            proved.add(key)
            curves: list = []
            for tone, label, _period, _kind in todo:
                curves += from_closes(closes, start, len(closes), label=labels.get(tone) or label, tones=(tone,))
            tile[KEY] = curves
            done += bool(curves)
        except Exception as exc:                                    # noqa: BLE001
            log.debug("ema overlay: stored tile %s failed: %s", key[0], exc)
    _hold_unproved(unproved - proved)
    return done
