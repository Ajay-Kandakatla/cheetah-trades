"""🥇 Luk card → its other frames (Daily · 60-min · 1-min) — ONE read-only GET per card (SPEC lukcharts rev 2 §3.3).

Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
trend" — and "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
correct moving averages on the charts".

The board serves the 5-minute face (luk.charts.board_block, stored facts only); this module serves only the frames the
card ASKS for (`?tfs=`), each in the 🚩 frame block's shape (gajjala.card_frames._frame_block's keys) so the 👀 Watch
`Frame` draws it. Only a name with a CARDED 🥇 read this session is charted — checked BEFORE any loader runs [C11].

NEVER WRITES [C10]. The minute loader (`read_only_day`) READS completed days from the 1-minute cache only — a cold prior
day is simply fewer hourly bars, never a provider call — and makes at most ONE minute fetch, for the session day; the
fetched frame is dropped, never cached. The daily bars come from `sepa.prices.closed_daily_frame(use_cache=False)` —
one fetch, nothing written — over the same 1y window the rule's facts use. Asking Daily alone loads no minute at all.

Engines by import, nothing recomputed: GG's `tile_payload` (1-minute bars, 9 / 21 EMA, volume average), Luk's own
`bars.build` frames (the hourly 9 / 21 EMA values `hourly_ref` reads), `board._ma_series` / `_ma_join` /
`_frame_to_bars` / `_vol_avg_series` (the daily curves over the FULL frame, then the window), the 👀 Watch's 04:00 axis,
the 🔀 blinker engine. Levels, labels and the legend are luk.charts'. An in-process answer cache (CACHE_TTL_SEC) and a
daily-frame cache (per session date), both under one lock, keep a re-open inside one card poll free. Display only: no
detector, gate, state, count, alert or ledger reads it. UNMEASURED.

2026-12-28 (Ajay: "clustering 9ema, 21 ema and 50 ema ... Can you add all three of these please in my charts"): the 1-min
and 60-min tiles carry the frame's own 50 EMA on `ema_overlay` (chart_maps.ema_overlay), over every close the frame's 9 /
21 read; never inside `curves`, no extra load. The key is absent under 50 bars. Daily already draws its 50.
"""
from __future__ import annotations

import copy
import logging
import threading
import time
from typing import Callable, Optional

from chart_maps import board
from chart_maps import ema_blink as EB
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import build as WB
from chart_maps.gajjala_watch import constants as WC

from . import bars as LB
from . import charts as LCH
from . import constants as LC
from . import daily as LD
from . import detectors as DT
from . import short_cards as SCD
from . import shorts as SH
from . import tab as LT
from .variant import LUK

log = logging.getLogger("chart_maps.luk.card_frames")

API_BASE = LUK.api_base + "/frames"            # "/chart-maps/luk/frames" — the route in chart_maps/api.py (test-pinned)
API_PATH = API_BASE + "/{symbol}"
BAD_SYMBOL_TEXT = "Not a ticker"
BAD_SETUP_TEXT = "Not a 🥇 setup"
NO_READ_TEXT = "No 🥇 card for {sym} this session — nothing to chart"
EMPTY_TEXT = "No {label} bars for {sym} yet"
FAULT_TEXT = "Could not build the charts for {sym}"
CACHE_TTL_SEC = LC.LUK_NEXT_READ_SEC           # derived — a re-open inside the card poll's cadence reuses the build
CACHE_MAX = LC.LUK_REREAD_MAX                  # derived — the most cards the board shows by default
DAILY_BARS = board.BARS_DEFAULT                # derived — the house daily window
DAILY_SPECS = tuple((LCH.MA_TONE.format(period=p), LCH.CURVE_LABEL.format(frame=LCH.frame_word(LCH.DAILY_TF), period=p),
                     p, "ema") for p in LD.EMA_SPANS)      # MA_SPECS-shaped (board.MA_SPECS)
AS_OF_FMT = "%H:%M ET"
ET_TAIL = " ET"
LONG_MARKER = {"kind": "buy", "label": "A+"}   # = luk.tab.tile_of's entry mark (a test pins equality)
LONG_MARKER_STATES = LT.TRADE_STATES + ("stopped",)   # = luk.tab.tile_of's marked states (a test pins equality)
_LOCK = threading.Lock()                       # [C11] guards both module caches (concurrent to_thread builds)
_ANSWERS: dict = {}                            # (sym, setup, session, want) → (monotonic t, answer)
_DAILY: dict = {}                              # (sym, session) → the closed daily frame
_clock = time.monotonic                        # tests pin it


# ── the ask ────────────────────────────────────────────────────────────────────────────────────────────────────────
def parse_tfs(v) -> tuple:
    """The asked frames: a comma list (or a list) ∩ luk.charts.FRAME_ORDER minus LUK.primary (the board's own face), in
    FRAME_ORDER. Empty / junk → every FRAME_ORDER frame but LUK.primary (the ⤢ ask)."""
    if isinstance(v, str):
        toks = [t.strip() for t in v.split(",")]
    elif isinstance(v, (list, tuple)):
        toks = [str(t).strip() for t in v]
    else:
        toks = []
    every = tuple(tf for tf in LCH.FRAME_ORDER if tf != LUK.primary)
    asked = {t for t in toks if t in every}
    return tuple(tf for tf in every if tf in asked) if asked else every


# ── the read-only minute loader [C10] ──────────────────────────────────────────────────────────────────────────────
def read_only_day(session) -> Callable:
    """The minute loader handed to luk.bars.load_days. A day BEFORE the session → the 1-minute cache READ only (a miss
    is None — never a fetch). The session day → the cache first when it is a completed day, else (or on a miss) ONE
    minute fetch, dropped after use. Nothing is ever written; `force` is ignored."""
    s = LB._as_date(session)

    def _load(sym, day, force=False, include_premarket=True, include_afterhours=True):
        from daytrading import data as dt_data
        d = LB._as_date(day)
        df = None
        if d < s:
            df = dt_data._mongo_get_day(sym, d)
        elif d == s:
            if s < dt_data._today_et():
                df = dt_data._mongo_get_day(sym, d)
            if df is None or getattr(df, "empty", True):
                df = dt_data._fetch_massive_minute(sym, d, d)
        if df is None or getattr(df, "empty", True):
            return None
        return dt_data._filter_sessions(df, include_premarket, include_afterhours)

    return _load


def _default_daily(sym, *, now=None, use_cache=False):
    from sepa import prices
    return prices.closed_daily_frame(sym, now=now, use_cache=False)


# ── caches [C11] ───────────────────────────────────────────────────────────────────────────────────────────────────
def _cap(d: dict) -> None:
    while len(d) > max(0, int(CACHE_MAX)):
        d.pop(next(iter(d)))


def _answer_get(key) -> Optional[dict]:
    with _LOCK:
        hit = _ANSWERS.get(key)
        if hit is None:
            return None
        if _clock() - hit[0] >= CACHE_TTL_SEC:
            _ANSWERS.pop(key, None)
            return None
        return copy.deepcopy(hit[1])


def _answer_put(key, out: dict) -> None:
    with _LOCK:
        _ANSWERS.pop(key, None)
        _ANSWERS[key] = (_clock(), copy.deepcopy(out))
        _cap(_ANSWERS)


def clear_caches() -> None:
    """Both caches emptied (tests)."""
    with _LOCK:
        _ANSWERS.clear()
        _DAILY.clear()


def _daily_frame(sym: str, session, now, load_daily, cache: bool):
    key = (sym, session.isoformat())
    if cache:
        with _LOCK:
            if key in _DAILY:
                return _DAILY[key]
    try:
        df = (load_daily or _default_daily)(sym, now=now, use_cache=False)
        df = LD.closed_before(df, session) if df is not None and len(df) else None
    except Exception as exc:                                   # noqa: BLE001 — the Daily frame serves its empty words
        log.debug("luk card_frames: daily of %s unavailable: %s", sym, type(exc).__name__)
        df = None
    if df is None or not len(df):
        return None
    if cache:
        with _LOCK:
            _DAILY[key] = df
            _cap(_DAILY)
    return df


# ── the frames ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _block(sym: str, tf: str, *, bars, curves, markers, lines, bands, vol_avg, axis, ema_blink, as_of_et) -> dict:
    """One frame in the 🚩 frame block's shape (gajjala.card_frames._frame_block's keys)."""
    return {"tf": tf, "label": LCH.option_label(tf),
            "tile": {"symbol": sym, "href": "", "bars": bars, "curves": curves, "markers": markers, "lines": lines,
                     "bands": bands, "stats": [], "why": "", "vol_avg": vol_avg},
            "axis": axis, "ema_cross": None, "uptrend": None, "held": None, "ema_blink": ema_blink,
            "ema_tail": None, "as_of_et": as_of_et, "stale": False, "source": None,
            "empty_text": None if bars else EMPTY_TEXT.format(label=LCH.option_label(tf), sym=sym)}


def _empty(sym: str, tf: str, lines) -> dict:
    return _block(sym, tf, bars=[], curves=[], markers=[], lines=list(lines), bands=[], vol_avg=None, axis=None,
                  ema_blink=None, as_of_et=None)


def _blink(curves, bars, tf: str) -> Optional[dict]:
    try:
        return EB.block_from_curves(curves, bars, tf=tf)
    except Exception as exc:                                   # noqa: BLE001 — a frame never breaks on it
        log.debug("luk card_frames: ema_blink %s unavailable: %s", tf, type(exc).__name__)
        return None


def _hhmm_et(bars) -> Optional[str]:
    hm = GT._hhmm(bars[-1].get("t")) if bars else None
    return hm + ET_TAIL if hm else None


def ema_labels(tf: str) -> dict:
    """{tone: "5-min 50 EMA", ...} for the 9 / 21 / 50 of one frame, in this board's own words (LCH.CURVE_LABEL)."""
    return {tone: LCH.CURVE_LABEL.format(frame=LCH.frame_word(tf), period=period)
            for tone, _l, period, _k in EO.SPECS}


def _with_50(block: dict, f, start: int, stop: int, tf: str) -> dict:
    """`block` with the frame's own 50 EMA on tile[EO.KEY], over ALL of `f`'s closes, cut to the drawn bars; no value =
    no key. Display only."""
    try:
        tone = EO.SPECS[-1][0]
        curves = EO.from_closes(f.df["close"], start, stop, label=ema_labels(tf)[tone], tones=(tone,))
        if curves:
            block["tile"][EO.KEY] = curves
    except Exception as exc:                                   # noqa: BLE001 — a frame never breaks on it
        log.debug("luk card_frames: ema overlay %s unavailable: %s", tf, type(exc).__name__)
    return block


def _vwap_curve(F, bars) -> Optional[dict]:
    try:
        vw = SH.rth_vwap(F)
    except Exception as exc:                                   # noqa: BLE001 — no curve then
        log.debug("luk card_frames: vwap unavailable: %s", type(exc).__name__)
        return None
    vals = [vw.get(b.get("t")) for b in bars]
    if not any(v is not None for v in vals):
        return None
    return {"tone": WC.VWAP_TONE, "label": LCH.VWAP_LABEL, "values": vals}


def _one_min(sym, setup, F, session, facts, read, card_lines, entry_marks, hourly) -> tuple:
    """(block, end) of the 1-minute frame — GG's tile_payload over Luk's frames, the levels of luk.charts."""
    tf = LB.ONE_MIN
    if F is None:
        return _empty(sym, tf, card_lines), None
    p = GB.tile_payload(F, tf)
    bars = list(p.get("bars") or [])
    if not bars:
        return _empty(sym, tf, card_lines), None
    curves = LCH.relabel(p.get("curves") or [], tf)
    blink = _blink(curves, bars, tf)
    if setup == LCH.PAS and tf == LC.LUK_PARABOLIC_TRIGGER_FRAME:
        vc = _vwap_curve(F, bars)
        if vc is not None:
            curves.append(vc)
    lines = (list(card_lines) + LCH.levels(setup, facts, tf=tf, hourly=hourly, ref_close=LCH._last_close(bars))
             + LCH.setup_lines(setup, facts, tf=tf))
    markers = GT._on_bars(list(entry_marks), bars) + LCH.setup_marks(setup, read, bars, tf=tf, session=session)
    end = WB.axis_end(session, bars)
    blk = _block(sym, tf, bars=bars, curves=curves, markers=markers, lines=lines,
                 bands=LCH.setup_bands(setup, facts, tf=tf), vol_avg=p.get("vol_avg"),
                 axis=LCH.axis_of(session, tf, bars, end), ema_blink=blink, as_of_et=_hhmm_et(bars))
    f = F.frame(tf)
    return _with_50(blk, f, f.today.start, f.today.stop, tf), end


def _hourly(sym, F, card_lines) -> dict:
    """The 60-min frame: EVERY hourly bar Luk's frames hold (prior sessions + today) and the hourly 9 / 21 EMA values
    `hourly_ref` reads — nothing recomputed. Card lines only: a higher frame's EMA is never a flat line here [C7]."""
    from chart_maps.support import _frame_bars
    tf = LB.HOURLY
    f = F.by.get(tf) if F is not None else None
    if f is None or not len(f):
        return _empty(sym, tf, card_lines)
    bars = _frame_bars(f.df)
    if not bars:
        return _empty(sym, tf, card_lines)
    names = LCH.curve_labels(tf)
    curves = []
    for tone, _l, _p in GB.EMA_TONES:
        vals = list(getattr(f, tone))
        if any(v is not None for v in vals):
            curves.append({"tone": tone, "label": names[tone], "values": vals})
    blk = _block(sym, tf, bars=bars, curves=curves, markers=[], lines=list(card_lines), bands=[], vol_avg=None,
                 axis=None, ema_blink=None, as_of_et=_hhmm_et(bars))
    return _with_50(blk, f, 0, len(f), tf)


def _daily(sym, df, card_lines) -> dict:
    """The Daily frame: the closed daily bars of the 1y frame the facts read, the last DAILY_BARS drawn, every
    LD.EMA_SPANS curve computed over the FULL frame first (board._ma_series), the 50-bar volume average the same way.
    Card lines only (the weekly level is legend-only here [C7])."""
    tf = LCH.DAILY_TF
    if df is None or not len(df):
        return _empty(sym, tf, card_lines)
    bars = board._frame_to_bars(df.tail(DAILY_BARS))
    if not bars:
        return _empty(sym, tf, card_lines)
    tile = {"bars": bars, "curves": []}
    ser = board._ma_series(df, specs=DAILY_SPECS)
    if ser:
        board._ma_join(tile, bars, ser, DAILY_SPECS)
    vol_avg = None
    vser = board._vol_avg_series(df)
    if vser:
        by = {d: i for i, d in enumerate(vser.get("dates") or [])}
        col = vser.get("values") or []
        vals = [col[by[b["t"]]] if b["t"] in by else None for b in bars]
        if any(v is not None for v in vals):
            vol_avg = {"period": board.VOL_AVG_PERIOD, "label": board.VOL_AVG_LABEL, "values": vals}
    return _block(sym, tf, bars=bars, curves=list(tile["curves"]), markers=[], lines=list(card_lines), bands=[],
                  vol_avg=vol_avg, axis=None, ema_blink=None, as_of_et=bars[-1].get("t"))


def _hourly_ref(F, read: dict) -> Optional[dict]:
    """[C8] The hourly reference AT THE FLUSH (the detector's own call at the touch bar's open) when the read has a
    `touch_bar_t`; else the one the latest 5-minute bar's open reads, flagged as not at the flush. None without frames
    or when no hourly bar closed by then."""
    if F is None:
        return None
    rf = read.get("facts") if isinstance(read.get("facts"), dict) else {}
    touch = rf.get("touch_bar_t")
    if touch:
        ref = LB.hourly_ref(F, DT._bar_open(touch, DT.FIVE))
        return dict(ref, at_flush=True) if ref else None
    last = F.as_of_bar_t.get(LUK.primary)
    if not last:
        return None
    ref = LB.hourly_ref(F, DT._bar_open(last, DT.FIVE))
    return dict(ref, at_flush=False) if ref else None


# ── the answer ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _store(store):
    if store is not None:
        return store
    from . import store as LS
    return LS.default()


def _doc_of(st, session, sym: str, setup: str) -> Optional[dict]:
    if setup in LC.LUK_SHORT_SETUPS:
        for d in st.short_reads(session) or []:
            if isinstance(d, dict) and str(d.get("symbol") or "").upper() == sym:
                return d
        return None
    d = st.get_read(session, sym)
    return d if isinstance(d, dict) else None


def _load_minutes(sym, session, now, load_day):
    try:
        prior, today, _failed = LB.load_days(sym, session, load_day=load_day or read_only_day(session))
        return LB.build(sym, session, now, prior, today)
    except Exception as exc:                                   # noqa: BLE001 — the minute frames serve their empty words
        log.debug("luk card_frames: minutes of %s unavailable: %s", sym, type(exc).__name__)
        return None


def _build(symbol, setup, now, tfs, store, load_day, load_daily, cache) -> dict:
    sym = ST.broker_symbol(symbol)
    if sym is None:
        return {"state": "bad_symbol", "reason": BAD_SYMBOL_TEXT}
    if not isinstance(setup, str) or setup not in tuple(LC.SETUPS) + tuple(LC.LUK_SHORT_SETUPS):
        return {"state": "error", "reason": BAD_SETUP_TEXT}
    now = GT._et(now)
    session, is_today, _in_window = LT.session_for(now)
    want = parse_tfs(tfs)
    key = (sym, setup, session.isoformat(), want)
    if cache:
        hit = _answer_get(key)
        if hit is not None:
            return hit
    doc = _doc_of(_store(store), session, sym, setup)
    read = (doc.get("setups") or {}).get(setup) if isinstance(doc, dict) else None
    if not isinstance(read, dict) or read.get("state") not in LT.TILE_STATES:
        return {"state": "no_read", "reason": NO_READ_TEXT.format(sym=sym)}          # [C11] no loader called
    read = dict(read)
    read.setdefault("setup", setup)
    facts = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
    short = setup in LC.LUK_SHORT_SETUPS
    card_lines = SCD.lines(read) if short else GT._tile_lines(read)
    st_ = read.get("state")
    entry = read.get("entry_bar_t")
    if short:
        entry_marks = ([{"date": entry, "kind": SCD.MARKER_KIND, "label": SCD.MARKER_LABEL}]
                       if st_ in SCD.MARKER_STATES and entry else [])
    else:
        entry_marks = [dict(LONG_MARKER, date=entry)] if st_ in LONG_MARKER_STATES and entry else []

    F = _load_minutes(sym, session, now, load_day) if (LB.ONE_MIN in want or LB.HOURLY in want) else None
    df = _daily_frame(sym, session, now, load_daily, cache) if LCH.DAILY_TF in want else None
    hourly = _hourly_ref(F, read)

    frames, end = [], None
    for tf in LCH.FRAME_ORDER:
        if tf not in want:
            continue
        if tf == LB.ONE_MIN:
            blk, end = _one_min(sym, setup, F, session, facts, read, card_lines, entry_marks, hourly)
        elif tf == LB.HOURLY:
            blk = _hourly(sym, F, card_lines)
        else:
            blk = _daily(sym, df, card_lines)
        frames.append(blk)

    embedded_lines = embedded_axis = None
    if F is not None:
        bars5 = list(((doc.get("tile") or {}) if isinstance(doc.get("tile"), dict) else {}).get("bars5") or [])
        embedded_lines = (LCH.levels(setup, facts, tf=LUK.primary, hourly=hourly, ref_close=LCH._last_close(bars5))
                          + LCH.setup_lines(setup, facts, tf=LUK.primary))
        if end is None:
            f1 = F.by.get(LB.ONE_MIN)
            end = WB.axis_end(session, [f1.t[i] for i in f1.today]) if f1 is not None else None
        embedded_axis = LCH.axis_of(session, LUK.primary, bars5, end)
    hourly_prefix = LB.HOURLY + "_"
    out = {"state": "ok", "symbol": sym, "setup": setup, "session": session.isoformat(), "is_today": bool(is_today),
           "as_of_et": now.strftime(AS_OF_FMT),
           "bar_t5": F.as_of_bar_t.get(LUK.primary) if F is not None else None,
           "tfs": list(want), "frames": frames, "embedded_lines": embedded_lines, "embedded_axis": embedded_axis,
           "legend": ([i for i in LCH.legend(setup, facts, hourly=hourly, read=read)
                       if str(i.get("key") or "").startswith(hourly_prefix)] if hourly else []),
           "text": None}
    out = GT._plain(out)
    if cache:
        _answer_put(key, out)
    return out


def build(symbol: str, setup: str = "", now=None, *, tfs=None, store=None, load_day=None, load_daily=None,
          cache=True) -> dict:
    """The frames answer for one card. Never raises: any fault → {"state": "error", "reason": FAULT_TEXT}. `store` /
    `load_day` / `load_daily` for tests (None → the Luk store, `read_only_day`, the no-write daily fetch); `cache=False`
    bypasses both caches."""
    try:
        return _build(symbol, setup, now, tfs, store, load_day, load_daily, cache)
    except Exception as exc:                                   # noqa: BLE001 — the view serves the fault, never a 500
        log.warning("luk card_frames: build failed: %s", type(exc).__name__)
        sym = ST.broker_symbol(symbol) if isinstance(symbol, str) else None
        return {"state": "error", "reason": FAULT_TEXT.format(sym=sym or "")}


__all__ = ["API_BASE", "API_PATH", "BAD_SYMBOL_TEXT", "BAD_SETUP_TEXT", "NO_READ_TEXT", "EMPTY_TEXT", "FAULT_TEXT",
           "CACHE_TTL_SEC", "CACHE_MAX", "DAILY_BARS", "DAILY_SPECS", "ema_labels", "parse_tfs", "read_only_day", "build",
           "clear_caches"]
