"""Chart-ready tiles for the three Chart Maps tabs.

WHY ONE ENDPOINT INSTEAD OF N FETCHES
-------------------------------------
A 24-tile grid assembled client-side is 1 board call + 24 `/sepa/price-bars`
round-trips, and every tile pops in separately. The geometry each tile needs
(which band, which lines, which marker) is also tab-specific, so putting it in
the browser means three different assembly paths in TypeScript. Instead the
server returns ONE uniform tile shape and the frontend renders it dumbly.

THE TILE CONTRACT (identical across tabs)
-----------------------------------------
    symbol, name, href            — where the tile links (SEPA detail + tab)
    bars   [{t,o,h,l,c,v}]        — daily candles, oldest first
    bands  [{kind,lo,hi,label}]   — filled price boxes (base, demand, supply)
    lines  [{price,label,tone}]   — horizontal levels (buy/stop/target/now)
    markers[{date,label,kind}]    — dated vertical marks
    stats  [{k,v}]                — the two or three numbers worth reading
    why    str                    — one line: why this chart is on the board
    theme  str|None               — quantum/nuclear/robotics/ai_semis/ai_infra

WHAT THIS MODULE DOES NOT DO
----------------------------
It never scans. Tabs 1 and 2 read caches that other schedulers fill
(`scanner.load_latest()`, `demand_reentry.cached_or_warm()`) and tab 3 reads a
Mongo ledger that only ever accumulates. A page load can therefore never block
on a 3-minute universe pass — the 524 that took the demand board down on
2026-08-14 came from exactly that mistake.

Not advice. Tab 3 in particular shows what DID happen to a sample of past
setups; it is a study aid, not a forecast.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# One definition of "closest to the level first, money flow breaks ties" for
# every demand board that is not the reached one (Ajay 2026-09-03). Pure module
# (no scan imports), so it is safe to import at module load even where the
# tests stub supply_demand.demand_reentry.
from supply_demand import demand_order as _order
# 🧱 The 1% pad under a demand floor (2026-09-30): a leaf module, safe at load.
# Tiles on the BOARD geometry spread `LP.pad_fields(src)` into their demand
# band (pad_lo / pad_pct, drawn as a lighter strip); lo/hi never move.
from supply_demand import level_pad as LP
# EMA 9 / 21 / 50 overlay (2026-12-28): display only, its own tile key; a leaf
# module that imports this one lazily.
from chart_maps import ema_overlay as EO

log = logging.getLogger("chart_maps.board")

# "ict" took the Into Supply SLOT on the page (Ajay 2026-09-03 late: "create a
# new chart maps tab for ICT Strategy, replace supply tab with this new tab").
# "supply" stays registered here so an old ?tab=supply bookmark still resolves
# on the backend; the frontend maps it to ict.
TABS = ("vcp", "topping", "zones", "supply", "ict", "deep_demand", "quick_bounce", "breaking", "gabbar", "undervalue", "zero_dte", "winners", "earnings", "keltner", "amd", "ipo", "key_levels", "dual_momentum", "ath", "resiliency", "fallen", "drop10", "high_beta", "doji_sweep", "golden_cross")

BARS_DEFAULT = 130          # ~6 months of daily bars — a base plus its run-up
BARS_MAX = 1260             # 5 years (Ajay 2026-09-06: 2 / 3 / 5-year windows on every dropdown)
# The shared price frame is 2y (~504 bars). A window past this many bars is
# served from the Support tab's deep 5y fetch (chart_maps.support._frame_for,
# one in-process cache) rather than a second price-cache period key that no
# cron refreshes (memory: a cached short period handed back a weeks-old frame).
DEEP_BARS_FROM = 480

# The smallest daily chart a tile will draw. Named 2026-09-18 so the Support
# tab's chart-only zooms (1w/2w, chart_maps.support.CHART_ONLY_LEVELS_FROM)
# can opt OUT of it by name instead of a caller retyping the number; every
# other caller keeps it as the default and draws exactly what it drew before.
BARS_FLOOR = 20
LIMIT_DEFAULT = 24
# 80 since 2026-08-27 (was 60): the gabbar tab shows ALL 66 covered names
# ("can you just show me all of them there") and 60 silently cut the ladder.
LIMIT_MAX = 80

# A VCP is only worth studying once it has actually tightened. vcp.py bands
# tightness as tight ≥70 / developing 40-69 / early <40; "Strong VCP" is the
# top band plus the scanner independently naming VCP as the entry setup.
STRONG_TIGHTNESS = 70

# "The relative strength (RS) ranking ... is no less than 70, but preferably in
# the 90s" — TTLAC §6 (ebook p.106) criterion 7; TLSW p.79. The trend template
# already enforces this, but it is carried separately so a rejection can NAME
# it: RS 43 is why AVGO was on this board and should not have been.
MIN_RS_RANK = 70

# Stage 2 requires "more up days and up weeks on above-average volume than down
# days and down weeks on above-average volume" (TLSW p.71-72). A ratio below 1
# means the opposite — institutions distributing into the base. Checked here
# directly because `accumulation_strength` only says "distributing" at <= 0.70,
# so AVGO's 0.91 reads "neutral" while failing the book's own test.
MIN_UP_DOWN_VOL_RATIO = 1.0

# Winners: the ledger races the measure-rule target against the stop over 21
# bars (patterns/history.py::_grade_pattern). Both touched on one bar counts
# as the stop, so `target_first` is already the pessimistic reading.
WIN_OUTCOME = "target_first"
LOSS_OUTCOME = "stop_first"

DISCLAIMER = ("Study board. Past pattern outcomes are a measured sample of what "
              "happened, not a forecast — position sizing and stops still decide "
              "the result. Not financial advice.")


# ---------------------------------------------------------------------------
# bars
# ---------------------------------------------------------------------------
def _norm_frame(df):
    """Lower-case the OHLCV columns. Returns None when unusable."""
    if df is None or getattr(df, "empty", True):
        return None
    out = df.rename(columns={c: str(c).lower() for c in df.columns})
    if not {"open", "high", "low", "close"} <= set(out.columns):
        return None
    return out


def _row_date(ts) -> str:
    return ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]


def _frame_to_bars(df) -> list[dict]:
    bars: list[dict] = []
    for ts, row in df.iterrows():
        try:
            bars.append({
                "t": _row_date(ts),
                "o": round(float(row["open"]), 4),
                "h": round(float(row["high"]), 4),
                "l": round(float(row["low"]), 4),
                "c": round(float(row["close"]), 4),
                "v": float(row.get("volume") or 0.0),
            })
        except Exception:
            continue
    return bars


# ---------------------------------------------------------------------------
# moving averages — 9 EMA / 20 SMA / 200 SMA (Ajay 2026-09-23)
# ---------------------------------------------------------------------------
# Ajay: "I need 9 EMA and 20 SMA on our charts and also 200 MA on our charts
# as check boxes.." The 200 is a SIMPLE average by his own answer, because
# Minervini's trend template and this app's SEPA gate both read the 200-DAY
# SMA — the line drawn on the chart has to be the same number as the gate that
# put the name on the board, or the chart argues with the board.
#
# THREE PERIODS, AND THEY ARE HIS THREE. No 50, no 21, no 10 "for
# completeness" (Rule #1 — never invent a level).
# The 50 SMA is drawn on the 📈 Golden Cross tab ONLY (Ajay 2026-12-20: "Where
# 50day MA crosses over 200 MA"), through `golden_cross_tab.EXTRA_MA` and
# `_ma_extra_curves` — never added here, so every other tab is unchanged.
#
# 2026-12-28 (Ajay: "clustering 9ema, 21 ema and 50 ema ... add all three of
# these please in my charts") supersedes "no 50, no 21" for DISPLAY: the 21 and
# 50 EMA are drawn through the tile's own `ema_overlay` key
# (`chart_maps/ema_overlay.py`), never through `curves`. MA_SPECS is unchanged.
#
# These are DRAWINGS. Nothing reads them: no board ordering, no filter, no
# sort, no alert, no gate (Rule #10). They are attached after the ranking is
# already decided, which is also why the tile order is byte-identical with and
# without them.
MA_SPECS: tuple[tuple[str, str, int, str], ...] = (
    ("ema9",   "9 EMA",   9,   "ema"),
    ("sma20",  "20 SMA",  20,  "sma"),
    ("sma200", "200 SMA", 200, "sma"),
)


def _ma_series(df, *, stamp=None, specs=None) -> Optional[dict]:
    """`{"dates": [...], "<tone>": [value|None, ...]}` for MA_SPECS, or None.

    `specs` (2026-12-20, the 📈 Golden Cross tab) is an `MA_SPECS`-shaped tuple
    to compute INSTEAD of `MA_SPECS`; `None` (every existing caller) computes
    `MA_SPECS` exactly as before.

    COMPUTED ON THE FRAME IT IS HANDED, AND THAT MUST BE THE FULL ONE. A 200
    SMA on a tile that only SHOWS 120 bars is still the true 200-bar average:
    the caller passes the untailed frame and the by-date alignment in
    `_ma_curves` cuts it down to the window afterwards, never the other way
    round. Computing after `.tail(days)` would quietly serve a 120-bar average
    under a "200 SMA" label, and it would change every time he moved the zoom.

    WARM-UP IS A GAP, NEVER A GUESS. The first `period - 1` bars carry None.
    pandas gives that for free on the SMA (`rolling(n)` needs n observations);
    the EMA does NOT — `ewm(..., adjust=False)` emits a value from the very
    first bar, which on a 4-bar frame is a "9 EMA" of four closes. It is
    masked to the same warm-up, so the two families cannot mean different
    things on one chart and so a frame shorter than a period yields an
    all-None column that `_ma_curves` drops entirely rather than drawing a
    line of nulls.

    `adjust=False` because that is what every EMA in this codebase already is
    (keltner.py:97, mood.py:157, support.py:1139). Matching the existing
    engines matters more here than any other convention.

    `stamp` (2026-09-24) formats the index into the SAME key the caller's bars
    carry, because the by-date join in `_ma_curves` is a string match. The
    default is `_row_date`, date-only, which is right for every daily tile —
    but the Support tab's INTRADAY frames stamp their bars
    `"%Y-%m-%d %H:%M"` in ET (`support._frame_bars`), and a date-only key
    matches none of them. That would not raise: every value would simply be
    None, every curve would be dropped as all-warm-up, and the averages would
    silently never appear on a 5-minute chart. Caller-supplied so the two can
    never drift.

    PURE. No I/O, no snapshot read — pandas over a frame the caller already
    holds in memory.
    """
    if df is None or getattr(df, "empty", True):
        return None
    if "close" not in getattr(df, "columns", []):
        return None
    close = df["close"].astype(float)
    n = int(len(close))
    _stamp = stamp or _row_date
    out: dict = {"dates": [_stamp(ts) for ts in df.index]}
    for tone, _label, period, kind in (specs or MA_SPECS):
        if n < period:
            # Not enough closes for this period to exist at all. An all-None
            # column, which the caller omits: a 200 SMA cannot exist on a
            # 79-bar frame and the chart must not imply that it does.
            out[tone] = [None] * n
            continue
        ser = (close.ewm(span=period, adjust=False).mean() if kind == "ema"
               else close.rolling(period).mean())
        # `_num` is the house NaN guard — a pandas NaN breaks the frontend's
        # JSON.parse and passes every `<=` comparison on the way there.
        vals = [_num(v) for v in ser.tolist()]
        for i in range(min(period - 1, n)):
            vals[i] = None
        out[tone] = vals
    return out


def _ma_curves(tile: dict, df, *, stamp=None) -> None:
    """Draw the three moving averages as CURVES on one tile, in place.

    A `line` in this payload is ONE price and renders horizontally by
    definition, which is right for a pivot or a stop and wrong for a moving
    average — so the MAs ride the same carrier the Keltner channel uses:
    `curves`, a value per bar.

    BY DATE AND NOT BY POSITION, for the same reason `_keltner_curves` is: the
    tile's bars can carry today's live extended-hours bar
    (`prices.with_today_bar`) that the cached frame does not have, and a
    positional tail would shift every average one bar left. A date with no
    value — the warm-up at the left edge, or a live bar the frame lacks —
    becomes a GAP (None), never a guess.

    Soft-fails: a frame that will not compute leaves the tile with its real
    bands and simply no MA lines. A drawing must never be able to empty a tile
    the rest of the board built correctly.
    """
    bars = tile.get("bars") or []
    if not bars:
        return
    # 📊 The served 50-bar volume average (2026-10-13) rides the SAME frame and
    # the SAME key as the MAs, so every MA call site serves it with no new one.
    # FIRST, before the "already on this tile" return below: a tile whose MAs
    # some earlier pass drew must still get its volume line. Its own guard,
    # because a volume read that throws must not cost the tile its MAs.
    try:
        _vol_avg(tile, df, stamp=stamp)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: volume average failed: %s", exc)
    have = {(c or {}).get("tone") for c in (tile.get("curves") or [])}
    if any(tone in have for tone, _l, _p, _k in MA_SPECS):
        return          # already on this tile
    try:
        ser = _ma_series(df, stamp=stamp)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: moving-average series failed: %s", exc)
        return
    if not ser:
        return
    _ma_join(tile, bars, ser, MA_SPECS)


def _ma_join(tile: dict, bars: list, ser: dict, specs) -> None:
    """The BY-DATE join of an `_ma_series` result onto the tile's bars, one
    curve per spec, appended in place. Shared by `_ma_curves` and
    `_ma_extra_curves` so the two can never join differently."""
    by_date = {d: i for i, d in enumerate(ser.get("dates") or [])}
    curves = []
    for tone, label, _period, _kind in specs:
        col = ser.get(tone) or []
        vals = [(col[by_date[str(b.get("t"))]]
                 if str(b.get("t")) in by_date else None) for b in bars]
        if not any(v is not None for v in vals):
            # Every value is None — the frame is shorter than the period, or
            # the window shows nothing but warm-up. OMIT the curve; a line of
            # nulls is a claim that the average exists.
            continue
        curves.append({"tone": tone, "label": label, "values": vals})
    if curves:
        tile["curves"] = list(tile.get("curves") or []) + curves


def _ma_extra_curves(tile: dict, df, specs, *, stamp=None) -> None:
    """Draw EXTRA moving averages (an `MA_SPECS`-shaped tuple) on one tile.

    2026-12-20, the 📈 Golden Cross tab: the 50 SMA rides here, on that tab
    only (`golden_cross_tab.EXTRA_MA` through the tile's `_bars["extra_ma"]`),
    so `MA_SPECS` and every other tab's charts stay exactly what they were.
    Same full-frame series and the same by-date join as `_ma_curves`; a tone
    already on the tile is skipped, an all-None curve is omitted, and any
    failure leaves the tile as it was. A drawing: nothing reads it.
    """
    try:
        bars = tile.get("bars") or []
        if not bars or not specs:
            return
        have = {(c or {}).get("tone") for c in (tile.get("curves") or [])}
        todo = tuple(s for s in specs if s[0] not in have)
        if not todo:
            return
        ser = _ma_series(df, stamp=stamp, specs=todo)
        if not ser:
            return
        _ma_join(tile, bars, ser, todo)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: extra moving averages failed: %s", exc)


# ---------------------------------------------------------------------------
# 📊 volume average — 50-bar simple mean, served over the FULL frame (2026-10-13)
# ---------------------------------------------------------------------------
# Ajay 2026-10-13: green / red volume under every chart plus "a thin 50-bar
# simple volume average (TOS VolumeAvg default)". The pane shipped computing
# that average in the browser over the bars the tile SHOWS — so a 120-bar tile
# spent its first 49 bars warming up, and an intraday tile drew no line at all
# until fifty bars of today existed. The backend holds the whole frame, so it
# serves the true average here and the frontend draws it (its own SMA stays as
# the fallback for tiles no backend builder touches).
#
# A DRAWING. Nothing reads it: no ordering, no filter, no gate, no alert.
VOL_AVG_PERIOD = 50                     # Ajay's number (DECISIONS 2026-10-13) — the TOS VolumeAvg default
VOL_AVG_LABEL = "50-bar avg volume"


def _vol_avg_series(df, *, stamp=None) -> Optional[dict]:
    """`{"dates": [...], "values": [value|None, ...]}` — the SIMPLE mean of the
    current and prior `VOL_AVG_PERIOD - 1` volumes, or None.

    The `_ma_series` rule, unchanged: computed on the frame it is HANDED, and
    that must be the untailed one; the by-stamp join in `_vol_avg` cuts it to
    the window afterwards. `stamp` is the caller's key, exactly as there.

    WARM-UP IS A GAP. The first `period - 1` bars are None, and so is every
    window that holds a volume that is missing, non-finite or negative — a hole
    in the data is a hole in the line, never a dip. That is the frontend
    fallback's own rule (lib/volumePane.ts `volumeSma`), so the served line and
    the fallback can never disagree about what counts. A zero volume is a real
    number and counts as zero.

    PURE. pandas over a frame the caller already holds.
    """
    if df is None or getattr(df, "empty", True):
        return None
    if "volume" not in getattr(df, "columns", []):
        return None
    vol = df["volume"].astype(float)
    # NaN, ±inf and negatives all become NaN; `rolling(n)` then needs n real
    # observations, so any window that touches one comes out NaN → None.
    vol = vol.where((vol >= 0) & (vol != float("inf")))
    n = int(len(vol))
    _stamp = stamp or _row_date
    dates = [_stamp(ts) for ts in df.index]
    if n < VOL_AVG_PERIOD:
        return {"dates": dates, "values": [None] * n}
    vals = [_num(v) for v in vol.rolling(VOL_AVG_PERIOD).mean().tolist()]
    for i in range(VOL_AVG_PERIOD - 1):
        vals[i] = None
    return {"dates": dates, "values": vals}


def _vol_avg(tile: dict, df, *, stamp=None) -> None:
    """Attach `tile["vol_avg"] = {"period", "label", "values"}`, in place.

    BY STAMP, NOT BY POSITION — the `_ma_curves` join: a bar the frame lacks
    gets None, never its neighbour's value. Omitted when every value is None
    (a frame shorter than 50 bars, a window of nothing but warm-up): an
    all-null line is a claim the average exists, and the frontend's fallback
    says what it can instead.

    IDEMPOTENT. A served average is never recomputed by a second pass; a stale
    `vol_avg: None` is overwritten. Soft-fails: a drawing never empties a tile.
    """
    bars = tile.get("bars") or []
    if not bars or tile.get("vol_avg"):
        return
    try:
        ser = _vol_avg_series(df, stamp=stamp)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: volume-average series failed: %s", exc)
        return
    if not ser:
        return
    by_date = {d: i for i, d in enumerate(ser.get("dates") or [])}
    col = ser.get("values") or []
    vals = [(col[by_date[str(b.get("t"))]] if str(b.get("t")) in by_date else None)
            for b in bars]
    if not any(v is not None for v in vals):
        return
    tile["vol_avg"] = {"period": VOL_AVG_PERIOD, "label": VOL_AVG_LABEL,
                       "values": vals}


def _snap_for(snaps: Optional[dict], sym: str) -> Optional[dict]:
    """The prefetched raw snapshot row for `sym`.

    `None` in means nobody prefetched — the caller keeps the legacy per-call
    behaviour (and a 2-arg `with_today_bar` stub keeps working). Otherwise a
    dict always comes back: `{}` for a symbol the bulk call did not answer,
    which reads as "fetched, absent" — no overlay, and NO second fetch.
    """
    if snaps is None:
        return None
    return snaps.get((sym or "").upper()) or {}


def _bulk_snaps_fanout(symbols) -> dict:
    """The SAME `_bulk_snaps` read for a universe-sized pool, its
    `prices._SNAP_CHUNK`-sized chunks fetched side by side on `BAR_WORKERS`
    threads (the bar-load pool; `prices._http` keeps one session per thread).

    Measured 2026-09-29 (🏔️ ATH, 2,709 names, in-container cProfile): the
    serial universe snapshot was 3.8 s of a 4.6 s warm request — 11 chunk
    calls one after another. Every chunk is one `_bulk_snaps` call, so the
    merged map is exactly what the serial call returns (a chunk that fails is
    `{}` either way). A pool of one chunk is the plain call.
    """
    syms = sorted({(s or "").strip().upper() for s in (symbols or []) if s})
    if not syms:
        return {}
    from sepa import prices
    size = int(getattr(prices, "_SNAP_CHUNK", 250) or 250)
    chunks = [syms[i:i + size] for i in range(0, len(syms), size)]
    if len(chunks) == 1:
        return _bulk_snaps(chunks[0])
    from concurrent.futures import ThreadPoolExecutor

    def _one(chunk):
        try:
            return _bulk_snaps(chunk) or {}
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: snapshot chunk of %d failed: %s", len(chunk), exc)
            return {}

    out: dict = {}
    with ThreadPoolExecutor(max_workers=min(BAR_WORKERS, len(chunks))) as pool:
        for part in pool.map(_one, chunks):
            out.update(part)
    return out


def _bulk_snaps(symbols) -> dict:
    """One `prices.bulk_snapshot` for the whole tile pool, or `{}`.

    The single place the board fetches live rows for the CHART paths. `{}` on
    an empty list or any failure: the closed bars still stand, every tile just
    loses its live overlay — the same failure mode `_live_snapshot` already
    has, now one chunk at a time instead of one symbol at a time.
    """
    syms = sorted({(s or "").strip().upper() for s in (symbols or []) if s})
    if not syms:
        return {}
    try:
        from sepa import prices
        return prices.bulk_snapshot(syms) or {}
    except Exception as exc:                                    # pragma: no cover
        log.debug("chart-maps: bulk snapshot for %d symbols failed: %s", len(syms), exc)
        return {}


def bars_for(symbol: str, days: int = BARS_DEFAULT,
             around: Optional[str] = None, pad_after: int = 25,
             min_bars: int = BARS_FLOOR,
             snap: Optional[dict] = None,
             frame_out: Optional[list] = None,
             frame=None) -> list[dict]:
    """Daily candles for `symbol`.

    `around` centres the window on a dated event (a pattern confirmation),
    keeping `days` bars of run-up before it and `pad_after` bars after so the
    outcome is visible. Without it, the trailing `days` bars.

    A date not in the frame falls back to the tail rather than returning empty
    — a missing session (holiday, halt, a ledger date recorded off-calendar)
    should degrade to a usable chart, not a blank tile.

    `min_bars` is the floor `days` is raised to. It defaults to BARS_FLOOR (20)
    — a 5-bar tile is unreadable — and is lowered ONLY by the Support tab's
    chart-only zooms, which ask for exactly the 5 or 10 sessions their label
    promises. Every other caller leaves it alone.

    `snap` (2026-09-21) is a raw `prices.bulk_snapshot` row the caller already
    fetched for this symbol. `None` = "fetch it yourself" (the legacy shape a
    2-arg `with_today_bar` stub expects); `{}` = "fetched, absent" — no fetch,
    no overlay. Every board loop now prefetches one bulk call per request, so
    the worker threads never open a connection: 80 tiles used to cost 80 TLS
    handshakes (and up to 3 per deep-window tile).

    `frame_out` (2026-09-23) is an out-list the FULL, UNTAILED frame is
    appended to — the one thing a caller cannot recover from the returned
    bars. The moving averages are computed on it (`_ma_curves`), and a 200 SMA
    read off a 120-bar tile would be a 120-bar average. Handing the frame back
    costs nothing and is the difference between one frame load per tile and
    two: `prices.load_prices` is a Mongo read, not a memory read.

    `frame` (2026-12-18, the SEPA card charts) is a daily frame the caller
    ALREADY holds — the `prices.bulk_cached_frames` shape, which is the
    `load_prices` shape. When it is given it is used INSTEAD of every load:
    no `load_prices` (so no TTL refusal, no provider fetch, no Mongo / parquet
    write on a GET) and no deep 5y branch. The today-bar overlay, the floor,
    the tail, `around` and `frame_out` behave exactly as before; the handed
    frame is never written to (`with_today_bar` returns a new frame). `None`
    keeps today's behaviour, call for call.
    """
    from sepa import prices
    days = max(int(min_bars), min(int(days or BARS_DEFAULT), BARS_MAX))
    _info = None
    try:
        if frame is None and days > DEEP_BARS_FROM and not around:
            # 2 / 3 / 5-year windows (Ajay 2026-09-06): the deep frame, today's
            # bar already overlaid by _frame_for; the shared 2y frame cannot
            # hold them. Event-centred windows (winners) never need it.
            from chart_maps import support as _support
            _res = _support._frame_for(symbol.upper(), days, with_closed=True,
                                       snap=snap)
            raw, _have, _as_of = _res[0], _res[1], _res[2]
            _closed = _res[3] if len(_res) > 3 else None    # a 3-tuple stub = no info
            # support._frame_for overlays today's bar but does not hand the
            # overlay info back, so the 2y/3y/5y windows dropped the
            # after-hours flag on the last bar (review 2026-09-14, D8).
            # Re-run the overlay on the CLOSED frame it returns to recover the
            # info — one snapshot read; the frame drawn stays _frame_for's.
            # Only a live verdict (appended / adjusted) is kept: a failed or
            # empty second read leaves info None, so _tag_live_bar's
            # zero-volume fallback still applies.
            _info = _overlay_info(prices, _closed, symbol.upper(), snap=snap)
        else:
            raw = frame if frame is not None else prices.load_prices(symbol.upper())
            # Today's live bar on the tile too (Ajay 2026-09-03, CHPT) — the same
            # overlay the Supply/Demand tab draws; stubs without it just skip.
            fn = getattr(prices, "with_today_bar", None)
            if fn is not None and raw is not None:
                try:
                    if snap is None:
                        raw, _info = fn(raw, symbol.upper())
                    else:
                        raw, _info = fn(raw, symbol.upper(), snap=snap)
                except Exception as exc:                        # pragma: no cover
                    log.debug("chart-maps: today-bar overlay %s failed: %s", symbol, exc)
        df = _norm_frame(raw)
    except Exception as exc:
        log.debug("chart-maps: bars %s failed: %s", symbol, exc)
        return []
    if df is None:
        return []

    # The frame goes back BEFORE any slicing — every window below is a cut of
    # this one, and the moving averages have to be read off the whole thing.
    if frame_out is not None:
        frame_out.append(df)

    if around:
        dates = [_row_date(d) for d in df.index]
        try:
            i = dates.index(str(around)[:10])
        except ValueError:
            i = -1
        if i >= 0:
            lo = max(0, i - days)
            hi = min(len(df), i + max(0, int(pad_after)) + 1)
            return _tag_live_bar(_frame_to_bars(df.iloc[lo:hi]), _info)
    return _tag_live_bar(_frame_to_bars(df.tail(days)), _info)


def _overlay_info(prices_mod, closed_frame, sym: str,
                  snap: Optional[dict] = None) -> Optional[dict]:
    """The prices.with_today_bar info for `sym` read off `closed_frame`, or
    None when the overlay is unavailable, failed, or had nothing live to say
    (info["appended"] / ["adjusted"] both False). PURE apart from the
    snapshot read inside with_today_bar — and not even that when `snap` is
    given (same None / {} rule as bars_for)."""
    fn = getattr(prices_mod, "with_today_bar", None)
    if fn is None or closed_frame is None:
        return None
    try:
        _df, info = fn(closed_frame, sym) if snap is None else fn(closed_frame, sym, snap=snap)
    except Exception as exc:                                    # pragma: no cover
        log.debug("chart-maps: deep today-bar overlay %s failed: %s", sym, exc)
        return None
    info = info or {}
    return info if (info.get("appended") or info.get("adjusted")) else None


def _tag_live_bar(bars: list, info: Optional[dict]) -> list:
    """`s: "pre"` / `"ah"` on the last bar when it is today's extended-hours
    print (prices.with_today_bar info — 2026-09-08), the flag the intraday
    frames already carry and PatternChart shades. Without info (the deep
    5-year frame overlays inside support._frame_for) a zero-volume bar dated
    today can only be the synthetic pre-market bar. RTH bars carry no flag."""
    if not bars:
        return bars
    last = bars[-1]
    src = str((info or {}).get("source") or "")
    if info is not None:
        if src in ("premarket", "afterhours") and str(info.get("date") or "") == str(last.get("t")):
            last["s"] = "pre" if src == "premarket" else "ah"
        return bars
    try:
        today = datetime.now(ET).date().isoformat()
    except Exception:                                          # pragma: no cover
        return bars
    if str(last.get("t")) == today and float(last.get("v") or 0) == 0:
        last["s"] = "pre"
    return bars


# ---------------------------------------------------------------------------
# shared tile helpers
# ---------------------------------------------------------------------------
def _name_for(symbol: str) -> Optional[str]:
    try:
        from sepa import company_names
        return company_names.name_for(symbol)
    except Exception:
        return None


def _theme(symbol: str) -> Optional[str]:
    try:
        from sepa import universe as U
        return U.theme_for(symbol)
    except Exception:
        return None


def _num(v) -> Optional[float]:
    """Coerce to a finite float, else None. Guards NaN reaching JSON."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def _href(symbol: str, tab: str = "supply") -> str:
    """Tile click target. Default = the Supply / Demand tab (Ajay 2026-09-03:
    "when ever I click on SEPA I need it to go Supply and Demand tab in all
    pages") — supersedes the 2026-08-17 "open straight on the Setup tab" ask
    for the vcp / zones / earnings / deep-demand / topping / gabbar tiles.
    Purposed deep links (winners → breakout, 0DTE → options, undervalue →
    analysis) keep their tab."""
    return f"/sepa/{symbol.upper()}?tab={tab}"


# Ajay 2026-09-03: "from all chart maps Demand zones remove anything that
# already did about 7% bounce from Demand Zone." A demand board is a list of
# names AT a level; once price has run 7% off the band the arrival he wanted
# to catch is over, and the tile is a story, not a setup. The scan that feeds
# these boards is cached for hours, so a name that touched at 10:00 and ran by
# 14:00 would otherwise sit on the board all afternoon — the gate therefore
# reads the LIVE print and falls back to the scan's last_price only when the
# tape is unreachable. Measured from the band TOP (price re-enters from above;
# the top is where the bounce starts). Applies to every demand board here:
# zones (reached | approaching × zone | order block) and deep demand.
BOUNCE_DONE_PCT = 7.0


def bounce_pct(price, band_hi) -> Optional[float]:
    """% that `price` sits above the band top; None when either is unusable."""
    px, hi = _num(price), _num(band_hi)
    if px is None or hi is None or hi <= 0:
        return None
    return (px - hi) / hi * 100.0


def already_bounced(price, band_hi, done_pct: float = BOUNCE_DONE_PCT) -> bool:
    b = bounce_pct(price, band_hi)
    return b is not None and b >= done_pct


def _room_prev_close(r: dict, live_px) -> Optional[float]:
    """The prior CLOSED bar's close behind the room read's broken-supply rule:
    with a live print the scan's last_price is the last closed bar it saw;
    on the scan basis the record's own `prev_close` (None on rows cached
    before 2026-09-05 = every supply band counts, the conservative side)."""
    if live_px is not None:
        return _num(r.get("last_price"))
    return _num(r.get("prev_close"))


def drop_low_room(rows: list, live: Optional[dict], min_room: Optional[float]) -> tuple:
    """(kept_rows, hidden_count, room_by_symbol) — the room floor on a demand
    board (Ajay 2026-09-05, TRU: "There is only 0.5% room"; "the same logic
    in Demand and deep demand zone ... more room atleast >5%"). Room is
    room_floor.room_block on the LIVE print when the tape has one (basis
    "live"), else the scan price ("scan"), to the first unbroken band
    overhead, the row's own entry band excluded. None = the house default
    (alert_gates.ALERT_MIN_ROOM_PCT via room_floor); 0 = off — every tile
    kept, the room still read and said. An unreadable room fails a real
    floor, the R:R-floor rule."""
    from supply_demand import room_floor as RF
    floor = RF.MIN_ROOM_DEFAULT if min_room is None else float(min_room)
    kept, hidden, rooms = [], 0, {}
    for r in rows:
        sym = (r.get("symbol") or "").upper()
        live_px = (live or {}).get(sym)
        px = live_px if live_px is not None else _num(r.get("last_price"))
        # RAW bands (review 2026-09-14, D1): room_block measures the room on
        # the proven set as before and names the unproven lid it skipped.
        room = RF.room_block(px, RF.row_bands(r, proven=False), RF.row_entry_band(r),
                             _room_prev_close(r, live_px),
                             "live" if live_px is not None else "scan")
        rooms[sym] = room
        if not RF.meets_room_floor(room, floor):
            hidden += 1
            continue
        kept.append(r)
    return kept, hidden, rooms


def _room_stat_row(rooms: dict, sym: str) -> dict:
    from supply_demand import room_floor as RF
    return {"k": "room", "v": RF.room_stat(rooms.get(sym))}


def _room_meta(min_room: Optional[float], hidden: int) -> dict:
    from supply_demand import room_floor as RF
    floor = RF.MIN_ROOM_DEFAULT if min_room is None else max(0.0, float(min_room))
    return {"min_room": floor, "min_room_default": RF.MIN_ROOM_DEFAULT,
            "hidden_low_room": hidden}


def _live_rows(symbols: list) -> dict:
    """The raw bulk_live_prices rows per symbol (price, prev_day_close, the
    day's low/open …). {} on any failure — same contract as _live_last."""
    syms = sorted({(s or "").upper() for s in symbols if s})
    if not syms:
        return {}
    try:
        from sepa import prices as _p
        return _p.bulk_live_prices(syms) or {}
    except Exception as exc:
        log.debug("chart maps: live prices unavailable for the bounce gate: %s", exc)
        return {}


def _live_last(symbols: list, rows: Optional[dict] = None) -> dict:
    """Live print per symbol for the bounce gate. {} on any failure — the
    scan's own last_price then decides, so a tape outage never empties a board
    or lets a stale one through unexamined. Pass `rows` (from _live_rows) to
    reuse one fetch."""
    live = rows if rows is not None else _live_rows(symbols)
    return {k: _snapshot_print(v) for k, v in live.items()}


# ---------------------------------------------------------------------------
# The PINNED index strip on the Back in Demand tab (Ajay 2026-09-16: "create a
# SPY demand and supply zone ... and also QQQ ... and keep them always in the
# in demand zone page"). It is NOT a tile and NOT a row: it is never filtered,
# ordered or gated by the board's controls (phase / room floor / liquidity /
# limit), and it is served on the WARMING branch too — a pinned strip that
# disappears while the board scans is not pinned.
#
# Structure is READ, never derived here: supply_demand.index_zones serves the
# doc its overnight job stored off CLOSED bars. Context only — it gates
# nothing, alerts nothing and claims no edge.
# ---------------------------------------------------------------------------
def _index_symbols() -> list:
    """The strip's symbols, so they ride the board's EXISTING bulk live-price
    fetch instead of adding a second provider call per request."""
    try:
        from supply_demand import index_zones as IZ
        return list(IZ.STRIP_SYMBOLS)
    except Exception:                                          # noqa: BLE001
        return []


def _index_strip(live: Optional[dict] = None, rows: Optional[dict] = None) -> dict:
    """`index_zones.PAYLOAD_KEYS` for the pinned strip — the strip's reads
    (SPY / QQQ + the macro rows, `index_zones.STRIP_SYMBOLS`) at BOTH
    resolutions (board / fine) with their closed-bar chart bars and the
    serve-time `progress` overlay.

    `live` is the board's own {SYMBOL: print} map when it already fetched one
    (the strip's symbols ride that fetch), and `rows` the bulk_live_prices
    rows that fetch returned (the today read needs the row, not just the
    print); only the strip's own symbols are handed on — a tile's row never
    reaches the strip. Passing `live` — even all-None after a tape outage —
    stops index_zones going back to the provider. None (the warming branch,
    which has no rows and therefore no fetch) lets it take one bulk snapshot
    of the strip's symbols.

    NEVER raises: a failure to read the index doc must not take the board
    down, so the empty shape with a reason is the worst case.
    """
    try:
        from supply_demand import index_zones as IZ
        prints = ({s: (live or {}).get(s) for s in IZ.STRIP_SYMBOLS}
                  if live is not None else None)
        strip_rows = ({s: r for s, r in (rows or {}).items() if s in IZ.STRIP_SYMBOLS}
                      if live is not None else None)
        return IZ.served(live=prints, rows=strip_rows)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("chart maps: index strip unavailable: %s", exc)
        note = "Index structure is unavailable right now."
        try:
            # ONE empty shape, owned by the module that defines the contract —
            # a degrade path that invents its own keys is how a page starts
            # branching on shape.
            from supply_demand import index_zones as IZ
            return IZ.empty_payload(note)
        except Exception:                                      # noqa: BLE001
            return {"date": None, "as_of": None, "indexes": {},
                    "stale_days": None, "stale_sessions": None,
                    "default_resolution": None, "note": note}


def _approach_badge(sym: str, band: Optional[dict], live_rows: dict, live: dict) -> Optional[dict]:
    """How the LIVE print reached the demand band, in writing (Ajay
    2026-09-08: "nearing demand zone from the top like falling or Bouncing
    back … I need the distinction in writing"). One read, alert_gates.
    approach_read — the same words the phone push carries. None when there is
    no live row (the scan print alone cannot say which way it moved today) or
    the read has nothing to add (resting inside the band)."""
    row = (live_rows or {}).get(sym) or {}
    px = (live or {}).get(sym)
    if not row or px is None or not band:
        return None
    from supply_demand import alert_gates as AG
    ap = AG.approach_read(px, band, row.get("prev_day_close"), row.get("low"))
    if not ap or ap.get("dir") == "resting":
        return None
    tone = {"bouncing": "good", "lifting": "good", "falling": "warn", "reclaiming": "warn"}.get(ap["dir"], "muted")
    txt = ap["text"]
    # "↓ falling into …" → "↓ Falling into …" for the chip; the why line keeps
    # the sentence case.
    chip = (txt[:2] + txt[2].upper() + txt[3:]) if len(txt) > 3 and txt[1] == " " else txt
    return {"text": chip, "tone": tone, "_dir": ap["dir"], "_text": txt}


def _snapshot_print(snap) -> Optional[float]:
    """The usable live print in one bulk_live_prices row: the last trade
    (extended hours included — the same field zone_bounce_alerts.
    print_from_snapshot reads, without its staleness drop) first, else the
    day bar close. A NON-POSITIVE value is MISSING, never a price: the day
    bar `price` is 0 before the open (portfolio/supply_watch.py, sepa/
    prices.py), and 0.0 fed to the bounce gate / live re-rank made every
    row STATE_UNKNOWN so the boards fell to money-flow order (2026-09-05
    fix). None lets the callers fall back to the row's scan price."""
    snap = snap or {}
    for key in ("last_trade_price", "price"):
        px = _num(snap.get(key))
        if px is not None and px > 0:
            return px
    return None


def _bounce_ref_hi(r: dict, phase: str, target: str) -> Optional[float]:
    """The band top the bounce is measured from: the order block when that is
    the target, else the demand band."""
    if target == "order_block":
        ob = (r.get("approaching_ob") if phase == "approaching" else r.get("in_ob")) or {}
        hi = _num((ob.get("block") or {}).get("hi"))
        if hi is not None:
            return hi
    return _num((r.get("entry_zone") or {}).get("hi"))


def drop_bounced(rows: list, ref_hi, live: Optional[dict] = None) -> tuple:
    """(kept_rows, dropped_count). `ref_hi(row)` gives the band top; `live`
    maps SYMBOL → live price (missing/None entries fall back to row last_price)."""
    live = live or {}
    kept, dropped = [], 0
    for r in rows:
        sym = (r.get("symbol") or "").upper()
        px = live.get(sym)
        if px is None:
            px = _num(r.get("last_price"))
        if already_bounced(px, ref_hi(r)):
            dropped += 1
            continue
        kept.append(r)
    return kept, dropped


def _live_px(r: dict, live: Optional[dict]):
    """The price a READ-TIME rank runs on: the live print when the tape has
    one, else the scan's last_price. Same fallback the bounce gate uses."""
    px = (live or {}).get((r.get("symbol") or "").upper())
    return px if px is not None else _num(r.get("last_price"))


def _disp_dist(r: dict, live: Optional[dict], read: Optional[dict], level_key: str):
    """Distance to print on an approaching tile: the LIVE % above the level when
    a fresh print is known (the same number the ranking used) — 0.0 once that
    print is AT or INSIDE the level (the rank already treats it as in; the
    stale scan number must not contradict it, 2026-09-05 fix) — else the
    scan's dist_pct. Ajay reads the badge to predict the order, so they must
    agree."""
    read = read or {}
    hi = _num((read.get(level_key) or {}).get("hi"))
    px = _live_px(r, live)
    if px is not None and hi is not None and px > 0:
        if px <= hi:
            return 0.0
        return round((px - hi) / px * 100.0, 2)
    return read.get("dist_pct")


def _dist_text(dist, above: str, inside: str) -> str:
    """'1.96% above it' — or 'now in the band' once the distance reads 0
    (the live print is at/inside the level)."""
    d = _num(dist)
    if d is not None and d <= 0:
        return f"now in {inside}"
    return f"{dist}% above {above}"


def _now_dist_text(dist, above: str, inside: str) -> str:
    """`_dist_text` with a leading 'now' in BOTH branches. PURE.

    `_dist_text` already says "now in the band" when the print is inside, and
    says nothing when it is above. A caller that wants "now …" either way used
    to prepend its own — and the deep tile then served
    "broke its 1st demand band (7% below it), now now in the 2nd band"
    (Ajay's screenshot, 2026-09-16). Fixed HERE, not in `_dist_text`: the
    order-block and tested-band sentences (`:2587,2594`) read
    "falling toward … — now in the block, down 4.1% in 6 sessions" and their
    served strings must not move.
    """
    text = _dist_text(dist, above, inside)
    return text if text.startswith("now ") else f"now {text}"


def _dist_badge(dist, noun: str) -> dict:
    d = _num(dist)
    if d is not None and d <= 0:
        return {"text": f"\u25c9 in {noun}", "tone": "good"}
    return {"text": f"\u2192 {dist}% above {noun}", "tone": "warn"}


def rerank_live(rows: list, key, live: Optional[dict]) -> list:
    """Ajay 2026-09-03: "keep the closest one to demand zones on the top. Of
    course CMF inflow too considered." The scan sorted these rows on ITS
    last_price, and that cache is warmed at 9:25 / 16:55 — by mid-session
    the name that was 2% out may be inside the band. Re-rank on the live
    print with the SAME per-board key the scan used (demand_order), so the
    two surfaces only ever differ by the price they were read at."""
    return sorted(rows, key=lambda r: key(r, px=_live_px(r, live)))


def _theme_rank(theme: Optional[str]) -> int:
    try:
        from sepa import universe as U
        return U.theme_rank(theme)
    except Exception:
        return 0 if theme else 99


# Chart window bounds for a zone tile. 130 = the non-Retina legibility limit
# (measured: candle gap falls under one device pixel past 127 bars at DPR 1);
# 252 = one trading year, just inside the Retina limit of 255.
ZONE_BARS_MIN = 130
ZONE_BARS_MAX = 252
# Padding so the oldest defining swing is not flush against the left edge.
ZONE_BARS_PAD = 15


def _zone_window(zone: Optional[dict], days: Optional[int] = None) -> int:
    """Bars needed to show the structure that defines this band. PURE.

    Falls back to the board default when a zone carries no `oldest_touch_bars`
    — an older cached payload, or a band built before the field existed.

    `days` (2026-09-14) is the Window dropdown. It used to be silently
    ignored on the zones / supply / deep-demand tabs because this value
    REPLACED it; a 5-year pick drew 130–252 bars. The window now only ever
    reaches further back than the dropdown, never less.
    """
    oldest = _num((zone or {}).get("oldest_touch_bars"))
    want = int(days) if isinstance(days, (int, float)) and days else 0
    if oldest is None:
        return max(BARS_DEFAULT, want)
    fit = int(min(ZONE_BARS_MAX, max(ZONE_BARS_MIN, int(oldest) + ZONE_BARS_PAD)))
    return max(fit, want)


def _lids_above(supply_zones: list, px, n: int = 2) -> list:
    """The `n` supply bands NEAREST ABOVE the print, nearest first. PURE.

    A band the print is inside counts (its top is the lid); a band entirely
    under the print is a broken lid and is never drawn as supply on a demand
    tile. With no usable print the list is returned as given (high→low), so
    an old payload degrades to the pre-2026-09-14 drawing rather than to
    nothing.
    """
    out = []
    for z in supply_zones or []:
        lo, hi = _num((z or {}).get("lo")), _num((z or {}).get("hi"))
        if lo is None or hi is None:
            continue
        out.append({**z, "lo": lo, "hi": hi})
    p = _num(px)
    if p is None or p <= 0:
        return out[:n]
    above = [z for z in out if z["hi"] >= p]
    above.sort(key=lambda z: (0.0 if z["lo"] <= p <= z["hi"] else z["lo"] - p))
    return above[:n]


def _stored_band(doc: Optional[dict], band: Optional[dict]) -> dict:
    """The store's full copy of a slimmed band (same lo/hi), so a tab that
    only holds {lo, hi, touches} can still size its window to the band's
    oldest touch. Falls back to the slim band itself."""
    lo, hi = _num((band or {}).get("lo")), _num((band or {}).get("hi"))
    if lo is None or hi is None:
        return band or {}
    for z in (doc or {}).get("bands") or []:
        if (abs((_num(z.get("lo")) or -1) - lo) < 0.005
                and abs((_num(z.get("hi")) or -1) - hi) < 0.005):
            return {**band, **z}
    return band or {}


# ---------------------------------------------------------------------------
# Sort — Ajay 2026-08-17: "the same logic as In demand page from supply demand
# such as volume sort and you gave a dedicated dropdown can you add them"
# ---------------------------------------------------------------------------
# WHY THIS IS A BACKEND PARAM AND NOT A CLIENT-SIDE RE-SORT
#
# The Breakouts page sorts rows it already holds, which is honest there — it
# holds every breakout. This board does not. `_finish` ranks, applies
# MAX_PER_THEME, and then loads price bars for only `limit + BAR_BUFFER` tiles,
# because loading frames for all 265 matches to display 24 took minutes on a
# cold cache. So a dropdown that re-ordered what is on screen would sort the 24
# tiles THEME PRIORITY already chose — "highest volume" would mean "highest
# volume among the names the theme ranking happened to pick", which reads
# identically and means something else entirely.
#
# Sorting here, before the cut, is the only version of this feature that
# answers the question the label asks.

def _f(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


# ---------------------------------------------------------------------------
# Liquidity — Ajay 2026-08-17: "we want to make that average turn over is high
# for these"
# ---------------------------------------------------------------------------
# He was right to ask. The board inherits the SEPA scanner's gate, and that gate
# is an OR (sepa/adr.py:45):
#
#     liquid = avg_dollar_vol >= $20M  OR  avg_shares >= 200,000
#
# The shares branch is there so a genuinely tradeable small-cap is not excluded
# for having a low price. But it also admits names that are nowhere near
# institutional turnover. Measured on the live board, 2026-08-17 — 7 of the 17
# strong-VCP names passed on SHARES ONLY:
#
#     ANTX  $1.5M/day     BOLD $4.1M     WEST $5.4M     EGBN $8.5M
#     DIN  $11.2M         UHAL $15.0M    CADL $15.4M
#
# On the Back in Demand page's own scale ANTX is "illiquid" and three more are
# "thin" — so the same stock was reading differently on two of his surfaces.
#
# The thresholds are IMPORTED, not re-declared, so the two boards can never
# drift apart again.
try:
    from supply_demand.demand_reentry import (LIQ_DEEP_USD, LIQ_OK_USD,
                                              LIQ_THIN_USD)
except Exception:                                   # pragma: no cover
    LIQ_DEEP_USD, LIQ_OK_USD, LIQ_THIN_USD = 50_000_000.0, 10_000_000.0, 2_000_000.0

LIQ_TIERS = {"deep": LIQ_DEEP_USD, "ok": LIQ_OK_USD, "thin": LIQ_THIN_USD,
             "any": 0.0}

# Default floor. "ok" = $10M/day, the demand page's "comfortably tradeable in
# retail size". Deliberately not "any": a study board that teaches him the shape
# of a $1.5M/day base is teaching him a pattern he cannot actually trade.
DEFAULT_MIN_TIER = "ok"

# Per-tab default floor. 🎢 High Beta: Ajay 2026-10-14, a screenshot of the Liquidity
# menu — "Give me all option and default to all in this please" — so every High-Beta
# name gets a chart; the $10M floor is one click away. Every other tab keeps "ok".
TAB_DEFAULT_MIN_TIER = {"high_beta": "any"}


def default_min_tier(tab: Optional[str]) -> str:
    """The floor a tab applies when the caller names none."""
    return TAB_DEFAULT_MIN_TIER.get(tab or "", DEFAULT_MIN_TIER)


def liquidity_tier(avg_dollar_vol: Optional[float]) -> Optional[str]:
    """Which tier this turnover sits in. PURE. Same scale as Back in Demand."""
    d = _f(avg_dollar_vol)
    if d is None:
        return None
    if d >= LIQ_DEEP_USD:
        return "deep"
    if d >= LIQ_OK_USD:
        return "ok"
    if d >= LIQ_THIN_USD:
        return "thin"
    return "illiquid"


def passes_liquidity(avg_dollar_vol: Optional[float], min_tier: str) -> bool:
    """Does this name clear the floor? PURE.

    An UNKNOWN turnover fails any real floor. The alternative — letting it
    through — means the one name whose liquidity we could not measure is the one
    that shows up unfiltered, which is exactly backwards.
    """
    floor = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER])
    if floor <= 0:
        return True
    d = _f(avg_dollar_vol)
    return d is not None and d >= floor


def tile_metrics(row: dict) -> dict:
    """Sortable numbers for one row, from either row shape. PURE.

    Two producers feed this board: SEPA scan rows (`sepa.scanner`) and
    demand-reentry rows (`supply_demand.demand_reentry`). They spell liquidity
    differently — `liquidity.avg_dollar_vol` vs `liquidity.avg_dollar_vol_50` —
    so both spellings are read rather than making the callers normalise.
    """
    row = row or {}
    liq = row.get("liquidity") or {}
    vol = row.get("volume") or {}

    avg_dollar = _f(liq.get("avg_dollar_vol")) or _f(liq.get("avg_dollar_vol_50"))
    today_vol = _f(liq.get("today_vol")) or _f(vol.get("last_vol"))
    avg_vol = _f(liq.get("avg_vol_50")) or _f(vol.get("avg_vol_50"))

    # rvol: prefer the one the producer computed (it knows whether the session
    # is partial and suppresses the number rather than publishing a fraction of
    # a day against a full one). Only derive when it did not.
    rvol = _f(liq.get("rvol"))
    if rvol is None and today_vol and avg_vol and avg_vol > 0:
        rvol = today_vol / avg_vol

    today_dollar = _f(liq.get("today_dollar_vol"))
    if today_dollar is None and today_vol is not None:
        px = _f(row.get("last_close")) or _f(row.get("last_price"))
        if px:
            today_dollar = today_vol * px

    # Retail + off-exchange come from an intraday TAPE pull, never from a daily
    # bar, so they are only present once `attach_tape` has run. Reading them
    # here (rather than in a second extractor) keeps one definition of every
    # sortable number.
    ven = row.get("venues") or {}
    ret = row.get("retail") or {}

    return {
        "volume": today_vol,
        "rvol": rvol,
        "turnover": today_dollar,
        "avg_turnover": avg_dollar,
        # Average SHARE volume — attach_velocity divides it by shares
        # outstanding. Kept separate from avg_turnover (dollars).
        "avg_shares": avg_vol,
        # % of shares outstanding traded on an average day. Filled by
        # attach_velocity (needs a per-symbol reference lookup); None until
        # then, and a None column triggers the honest sort_unavailable note.
        "velocity": None,
        # The 🧨 read's score. Filled by attach_explosive from
        # `supply_demand.explosive.read()` — and ONLY in the branch where the
        # study measured a separation. In the null branch there IS no score,
        # so the column stays None and the ORDERING never reads it: it keys on
        # `explosive.explosive_key`, which falls back to floor-held + room.
        # A metric column that invented a number here would put a ranking on
        # his screen this app has not earned.
        "explosive": None,
        # The 🪜 band-structure ordering has no metric COLUMN at all, and that
        # is deliberate: the ceiling and the floor are two numbers, not one,
        # and collapsing them into a single sortable float here would be the
        # composite score this app has not measured. The key is declared so the
        # dropdown key resolves and is ALWAYS None — but a None column is not
        # what keeps `_finish`'s cut on the default order (it would only push
        # every tile into the same "missing" bucket and drop the theme lead).
        # `POST_CUT_SORTS` is what keeps it: `is_explicit_sort` excludes this
        # key, so `_finish` ranks and cuts exactly as it does by default, and
        # the real ordering runs in `board()` on
        # `band_structure.band_structure_key` over the tiles it cut to.
        "band_structure": None,
        # 🔀 The 9/21 EMA blinker (2026-11-15, SPEC blinker §3.7) — a POST-CUT
        # sort like 🪜: declared so the dropdown key resolves, ALWAYS None. The
        # read lives on the tile (`attach_ema_blink`, after the cut, where the
        # bars exist) and the ordering runs in `board()` on
        # `chart_maps.ema_blink.sort_key` — never on this column.
        "ema_blink": None,
        "conviction": _f((row.get("conviction") or {}).get("score")
                         if isinstance(row.get("conviction"), dict)
                         else row.get("conviction")),
        "rs": _f(row.get("rs_rank")),
        "change": _f(row.get("day_change_pct")),
        # Same three the Back in Demand dropdown offers, same field names.
        "dark": _f(ven.get("dark_pct")),
        "retailimb": _f(ret.get("imbalance_pct")),
        "retailpct": _f(ret.get("retail_pct_of_volume")),
    }


# The `tile_metrics` columns whose TILE-level key belongs to an attacher, not
# to the builder (2026-09-29). `attach_explosive` and `attach_band_structure`
# are idempotent by KEY PRESENCE (None is a real answer to them), so a builder
# that spreads `tile_metrics` flat onto the tile hands them a key that is
# already there — always None — and they skip the tile: no 🧨 / 🪜 read on the
# tab, and both sorts fall to an all-None column (found live on 🔑 Key Levels,
# 🌀 AMD and Keltner). The `_m` sort columns keep every key; only the FLAT
# spread drops these. Every flat spread goes through `published_metrics`.
# WIDENED 2026-11-15 (🔀 blinker, SPEC blinker §3.7): + ema_blink —
# `attach_ema_blink` is idempotent by key presence the same way.
ATTACH_OWNED_KEYS = ("explosive", "band_structure", "ema_blink")


def published_metrics(m: Optional[dict]) -> dict:
    """`tile_metrics` output minus `ATTACH_OWNED_KEYS` — the part a builder may
    spread flat onto a tile. PURE; never mutates `m` (the same dict usually
    goes on to `_m`, where the sorts need every column)."""
    return {k: v for k, v in (m or {}).items() if k not in ATTACH_OWNED_KEYS}


# Dropdown options, in the order they are offered. `theme` is the default and
# keeps the board's existing behaviour exactly.
# Mirrors the Back in Demand dropdown (DemandReentryPanel.tsx SORTS) so the two
# surfaces mean the same thing by the same word — Ajay 2026-08-17: "exactly what
# you did in the other place". Retail imbalance, retail % and off-exchange % are
# the three that make it HIS dropdown rather than a generic one; they need the
# tape pull below. The trailing four have no equivalent there but come free from
# the scan row, so they are offered rather than withheld.
# Ajay 2026-08-17, on this dropdown:
#   "Remove default themes checked and AI sector from drop down… Volume instead
#    or turn over. What is turn over is it average volume?"
#
# THE WORD "TURNOVER" IS GONE FROM THIS DROPDOWN. It never meant average volume:
#   volume        today's SHARES traded          3.8M
#   turnover      today's DOLLARS traded         $265M   (shares x price)
#   avg_turnover  50-day average DOLLARS/day     $370M
# Three volume-ish entries with two different units and one ambiguous label is
# what made the question necessary. `turnover` is dropped — it ranks nearly the
# same names as today's volume, differing only by price — and the survivors say
# their unit in the label.
#
# `avg_turnover` STAYS despite carrying the word internally: it is the number
# behind the liquidity floor he asked for earlier the same day ("we want to make
# that average turn over is high for these"), and its key is referenced by
# `passes_liquidity`. Only its label changes.
SORTS: dict[str, str] = {
    "default": "⭐ Best setup first",
    "retailimb": "🧍 Retail imbalance",
    "retailpct": "🧍 Retail % of volume",
    "dark": "🟣 Off-exchange %",
    "rvol": "📊 Relative volume",
    "volume": "📈 Volume today (shares)",
    "avg_turnover": "🏦 Avg daily volume ($)",
    "velocity": "🐆 % of shares traded/day",
    "conviction": "🏆 Conviction",
    "rs": "⚡ RS rank",
    # The 🧨 read (2026-09-15). The internal key is `explosive` — the
    # tabUsageKey and the ✨ NEW entry use the KEY, so renaming the label is a
    # one-string change. "Burst" rather than "Explosive" on purpose: the
    # 🚀 Explosive Growth tab already owns that word in Chart Maps, and two
    # chips on one tile using one word for two things is a reading problem.
    "explosive": "🧨 Burst first",
    # The 🪜 band-structure ordering (Ajay 2026-09-16: "prioritize stock by the
    # thinnest over head or Supply zone where ever is applicable" + "support
    # bands are bigger and atleast another one very close"). One key, both
    # asks. Unlike every other entry in this dict it is NOT applied inside
    # `_finish`: the read keys on the LIVE print, which does not exist until
    # `attach_live_now` has run — so the ordering happens in `board()` and says
    # so (`band_structure.BOARD_SCOPE_NOTE`).
    "band_structure": "🪜 Thin ceiling, layered floor",
    # 🔀 The 9/21 EMA blinker (2026-11-15). A POST-CUT sort (below): it orders
    # the tiles the default cut chose, never selects them. The literal equals
    # `chart_maps.ema_blink.sort_label()` (pinned by a test — that function
    # builds it from the EMA_FAST / EMA_SLOW constants).
    "ema_blink": "🔀 closest to the 9/21 cross",
}

# Sorts that are NOT applied inside `_finish`, because the read they order by
# does not exist yet when `_finish` runs: the 🪜 band-structure key needs the
# LIVE print, which `attach_live_now` only fetches in `board()` — after the
# board has been cut to `limit`.
#
# THEY MUST NOT TAKE THE `explicit` BRANCH. An explicit sort deliberately
# REPLACES the theme ranking and skips the per-theme spread, which is right
# for a column `_finish` can actually order on; for a post-cut sort it would
# silently change WHICH tiles reach the page (measured 2026-09-16: a board
# that cut to ['RKLB','NVDA','ZZZZ'] by default cut to ['ZZZZ','RKLB','NVDA']
# the moment the 🪜 sort was picked) while `_band_structure_sort`'s own note
# tells him the board is "showing its default order". A post-cut sort orders
# the page; it never selects it. The 🧨 sort is the other precedent and the
# opposite case — it IS applied in `_finish`, over every tile, before the cut.
# WIDENED 2026-11-15: + ema_blink — the 🔀 read needs the tile's bars, which
# `_finish` only attaches after the cut.
POST_CUT_SORTS = ("band_structure", "ema_blink")


def is_explicit_sort(sort: str) -> bool:
    """True when `sort` is a metric ranking `_finish` itself applies — the one
    thing that drops the theme lead and the per-theme cap. A post-cut sort is
    NOT explicit: it reorders the page after the cut and must leave the cut
    alone."""
    return (sort != DEFAULT_SORT and sort in SORTS
            and sort not in POST_CUT_SORTS)

# Sorts that cannot be answered from a daily bar. Choosing one triggers the tape
# pull; without it the column is null for every row and the "sort" is a no-op
# that silently returns the default order — which is what happens on the demand
# page today, where only the top 15 rows are ever enriched.
TAPE_SORTS = ("retailimb", "retailpct", "dark")

# The non-explicit ordering: the tab's own score (base tightness for VCP, R:R
# for demand), optionally led by theme when `themes_first` is on.
#
# It used to be the key "theme", labelled "🤖 AI sectors (default)" — which was
# two claims in one entry. The theme lead is the CHECKBOX; this is the ordering
# that applies when no metric is chosen. Separating them is what lets the
# checkbox default OFF (Ajay 2026-08-17: "Remove default themes checked and AI
# sector from drop down") without also removing the concept of a default order.
DEFAULT_SORT = "default"

# Themes no longer lead by DEFAULT — Ajay 2026-08-17: "Remove default themes
# checked". The checkbox stays, so the AI-ecosystem lead is one click away; it
# is simply no longer imposed on a board he opens to study whatever is working.
#
# Note this is narrower than his standing "breakout lists lead with AI sectors"
# rule: /chart-maps is a study surface, not a breakout list, and the ranking it
# forced was also silently reshuffling the per-theme spread cap underneath every
# other control on the page.
THEMES_FIRST_DEFAULT = False


# Tape enrichment budget. Mirrors demand_reentry's own numbers so the two
# surfaces cost the same per row; the board only ever enriches the tiles it is
# about to show, which is far fewer than the demand page's 15-of-hundreds.
TAPE_BUDGET_SEC = 25.0
TAPE_WORKERS = 6
# How deep to enrich before re-sorting on a tape metric, as a multiple of the
# page size. 3x24 = 72 tape pulls at 6 workers inside a 25s budget.
TAPE_POOL_MULT = 3


# Descriptive velocity bands, NOT book thresholds — a label for how fast the
# share supply turns over. AVGO trades ~0.3%/day of a 4-billion-share supply:
# every dollar of demand meets an ocean of stock, which is why it cannot "run
# like a cheetah" no matter how pretty the zone (Ajay 2026-08-25). The floor
# and the R:R rank never measured this; now the tile says it.
VELOCITY_FAST_PCT = 2.0
VELOCITY_SLOW_PCT = 0.5
VELOCITY_BUDGET_SEC = 3.0
VELOCITY_WORKERS = 8


def attach_velocity(tiles: list, budget_sec: float = VELOCITY_BUDGET_SEC) -> int:
    """Fill _m['velocity'] (% of shares outstanding traded on an average day).

    Share counts come from short_interest.client._shares_outstanding — the
    one existing source, Massive reference, process-cached, and honestly
    labelled OUTSTANDING (a true free float is not in the feed). Time-boxed
    and failure-isolated like attach_tape: a missing count leaves velocity
    None, never sinks a board.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from concurrent.futures import TimeoutError as _FT
    from short_interest.client import _shares_outstanding

    todo = [t for t in tiles
            if (t.get("_m") or {}).get("velocity") is None
            and (t.get("_m") or {}).get("avg_shares")]
    if not todo:
        return 0
    done = 0
    pool = ThreadPoolExecutor(max_workers=VELOCITY_WORKERS)
    try:
        futs = {pool.submit(_shares_outstanding, t["symbol"]): t for t in todo}
        for fut in as_completed(futs, timeout=budget_sec):
            t = futs[fut]
            try:
                shares = fut.result(timeout=0.1)
            except Exception:
                continue
            avg = (t.get("_m") or {}).get("avg_shares")
            if shares and avg:
                t["_m"]["velocity"] = round(avg / shares * 100.0, 2)
                done += 1
    except _FT:
        pass                       # the rest stay None — degrade, don't block
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return done


def _velocity_decor(tiles: list) -> None:
    """Stat + badge from a filled velocity. Only names with a number get a
    row — '—' on every gabbar/ledger tile would be noise, not honesty."""
    for t in tiles:
        v = (t.get("_m") or {}).get("velocity")
        if v is None:
            continue
        t.setdefault("stats", []).append({"k": "Float/day", "v": f"{v:.2f}%"})
        if v >= VELOCITY_FAST_PCT:
            t.setdefault("badges", []).append(
                {"text": f"🐆 Fast supply — {v:.1f}%/day", "tone": "good"})
        elif v <= VELOCITY_SLOW_PCT:
            t.setdefault("badges", []).append(
                {"text": f"🐘 Heavy supply — {v:.2f}%/day of shares", "tone": "muted"})


# ===========================================================================
# 🧨 The explosive read (2026-09-15)
# ===========================================================================
# Ajay 2026-09-14: a per-stock read of how likely a name in / arriving at a
# demand band is to travel >= 5% toward the first supply band, evaluated
# BEFORE it ranks, and offered as an ordering on every tab.
#
# WHERE IT RUNS, AND WHY HERE. Server-side, in `_finish`, over EVERY tile —
# not the `limit x TAPE_POOL_MULT` pool the tape and velocity sorts use. That
# pool exists because those two need a per-symbol network lookup per name; this
# read is one Mongo query for the whole board plus ~0.3ms of pure arithmetic
# per tile, so ranking the survivors instead of the whole match set would be a
# cap with no cost behind it — and "🧨 first" would silently mean "🧨 first
# among the two dozen the default order happened to choose".
#
# The read is attached on EVERY request regardless of `sort`, because the chip
# renders on every tab (`PatternChart` reads `tile.explosive`) and a second
# request for it would be a second fan-out over the same store.
#
# NOTHING HERE GATES ANYTHING. It is an ordering and a chip; no alert, no lane,
# no liquidity floor, no room floor. `test_SOURCE_GUARD_the_score_never_gates_
# an_alert_or_a_lane` makes any future wiring a deliberate act.
EXPLOSIVE_SORT_UNAVAILABLE = ("No demand-band read for these names — the board "
                              "is showing its default order.")


def _explosive_px(tile: dict):
    """The print the read keys on. Tiles spell it two ways depending on which
    producer built them (`last_price` on the scan-row tabs, `last_close` on the
    ledger tabs); reading both here keeps the callers dumb, exactly as
    `tile_metrics` does for liquidity."""
    px = _f(tile.get("last_price"))
    return px if px is not None else _f(tile.get("last_close"))


def attach_explosive(tiles: list) -> int:
    """Fill `tile['explosive']` (the whole read) and `_m['explosive']` (score).

    ONE `zone_store.load_latest` over every symbol on the board, then a pure
    per-tile read. Returns how many tiles came back with a read.

    Fails OPEN and SILENT: a cold store, a legacy doc with no `feat` block, a
    name with no demand band under the print — each leaves `tile['explosive']`
    None, the chip hidden and the tile sorted LAST. It never drops a tile and
    never raises: this is decoration plus an ordering, and a board that 500s
    because a study module moved would be a far worse trade than a board with
    no chips.

    Idempotent by KEY PRESENCE (not truthiness — None is a real answer here),
    so `board()` can call it again for the tabs that never reach `_finish`
    without paying for a second Mongo query.
    """
    todo = [t for t in tiles if isinstance(t, dict) and t.get("symbol")
            and "explosive" not in t]
    if not todo:
        return 0
    try:
        from supply_demand import explosive
        from supply_demand import zone_store
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: explosive unavailable: %s", exc)
        return 0

    syms = [str(t["symbol"]).upper() for t in todo]
    try:
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("chart-maps: zone_store read failed for explosive: %s", exc)
        docs = {}

    # The KC / AMD grades only get joined when the measurement actually
    # selected one of them. Both read INVERTED against placebo on 2026-09-14,
    # so in the expected (null) branch this second Mongo read never happens.
    tb_rows: dict = {}
    if any(str(k).startswith(("kc_", "amd_"))
           for k in (getattr(explosive, "SELECTED", ()) or ())):
        try:
            from supply_demand import turning_bullish as TB
            for r in (TB.stored() or {}).get("rows") or []:
                if r.get("symbol"):
                    tb_rows[str(r["symbol"]).upper()] = r
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: turning_bullish join unavailable: %s", exc)

    done = 0
    for t in todo:
        sym = str(t["symbol"]).upper()
        try:
            read = explosive.read(doc=docs.get(sym), px=_explosive_px(t),
                                  day_low=_f(t.get("day_low")),
                                  tb_row=tb_rows.get(sym), symbol=sym)
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: explosive read %s failed: %s", sym, exc)
            read = None
        t["explosive"] = read
        m = t.get("_m")
        if isinstance(m, dict):
            m["explosive"] = (read or {}).get("score")
        if read is not None:
            done += 1
    return done


def attach_ema_blink(tiles: list, now=None) -> int:
    """🔀 Fill `tile['ema_blink']` — the 9/21 EMA blinker block — off the
    tile's own DAILY bars (2026-11-15, SPEC blinker §3.7; Ajay: "Or atleast
    closing in on other tabs for me"). Returns how many tiles got a block.

    The `attach_explosive` shape: idempotent by KEY PRESENCE (None is a real
    answer — "not covered"), fail-open, never raises, never drops a tile. ONE
    engine: `chart_maps.ema_blink.block_from_bars` → `ema_cross.blink_from_bars`
    (the house `_masked_ema`; no second EMA here).

    THE LIVE BAR (critique C1): during RTH `with_today_bar` makes the last
    daily bar today's FORMING bar, untagged. `daily_through(now)` — computed
    ONCE per call — drops every bar stamped today until today's close
    (`rth_close_time`, the half-day clock included), so the block always reads
    the latest CLOSED daily bar. Crossed-up blinks only on the cross bar itself
    (`GC.BLINK_DAILY_UP_MAX_BARS`). A tile without bars → None, never faked.
    """
    todo = [t for t in tiles if isinstance(t, dict) and t.get("symbol")
            and "ema_blink" not in t]
    if not todo:
        return 0
    try:
        from chart_maps import ema_blink as EB
        from chart_maps.gajjala import constants as GC
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: ema blink unavailable: %s", exc)
        return 0
    try:
        through = EB.daily_through(now)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: ema blink clock unavailable: %s", exc)
        return 0
    done = 0
    for t in todo:
        bars = t.get("bars")
        blk = None
        if isinstance(bars, list) and bars:
            try:
                blk = EB.block_from_bars(bars, tf=EB.DAILY_FRAME, through=through,
                                         up_max_bars=GC.BLINK_DAILY_UP_MAX_BARS)
            except Exception as exc:                            # noqa: BLE001
                log.debug("chart-maps: ema blink %s failed: %s", t.get("symbol"), exc)
                blk = None
        t["ema_blink"] = blk
        if blk is not None:
            done += 1
    return done


def _ema_blink_board(out: dict, now=None) -> None:
    """🔀 The board-level half of the blinker, run by `board()` for EVERY tab
    right after `attach_explosive`: the per-tile attach, the long words ONCE per
    payload (`ema_blink_info`, critique C8 — the tile carries only the short
    title), and the opt-in POST-CUT order. The sort runs only when the served
    `sort` is the blink key AND the tab offers it (a tab serving its own
    `sorts` gets the dot, not the sort — HIS CALL #9). Never raises."""
    tiles = out.get("tiles") or []
    try:
        n = attach_ema_blink(tiles, now=now)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: ema blink attach failed: %s", exc)
        return
    try:
        from chart_maps import ema_blink as EB
        from chart_maps.gajjala import constants as GC
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: ema blink words unavailable: %s", exc)
        return
    if n:
        try:
            out["ema_blink_info"] = EB.info()
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: ema blink info failed: %s", exc)
    offered = {s.get("key") for s in (out.get("sorts") or []) if isinstance(s, dict)}
    if out.get("sort") == GC.BLINK_SORT_KEY and GC.BLINK_SORT_KEY in offered:
        try:
            tiles.sort(key=EB.sort_key)                         # stable: the non-blinking tail keeps its order
            if not any((t.get("ema_blink") or {}).get("blink") for t in tiles
                       if isinstance(t, dict)):
                out["sort_unavailable"] = EB.sort_unavailable()
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: ema blink sort failed: %s", exc)


def _live_from_snaps(tiles: list, raw: dict) -> dict:
    """`_live_snapshot`'s answer built from an ALREADY-fetched raw map.

    Same symbol set, same reshape (`prices.bulk_live_prices`), zero network.
    A symbol the raw map does not hold is simply absent, exactly as it would be
    from a fetch that did not answer for it. `{}` on any failure.
    """
    syms = sorted({(t.get("symbol") or "").upper() for t in tiles or []
                   if isinstance(t, dict) and t.get("symbol")})
    if not syms:
        return {}
    try:
        from sepa import prices as _p
        return _p.bulk_live_prices(
            syms, snaps={s: raw[s] for s in syms if s in (raw or {})}) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart maps: live reshape from the prefetched map failed: %s", exc)
        return {}


def _live_snapshot(tiles: list) -> dict:
    """ONE `bulk_live_prices` fan-out for the tiles that are actually shown.

    The 🎯 read and the extended-hours `now` line want the SAME snapshot row —
    the print, the day's low, the day change and the previous close — so the
    board makes the call once and feeds it to both overlays. `{}` on any
    failure (never None, so `attach_live_now(live={})` does not quietly refetch
    and a tape outage costs one honest fallback to the scan print, not two
    network round trips)."""
    return _live_rows([t.get("symbol") for t in tiles or []
                       if isinstance(t, dict) and t.get("symbol")])


def _session_day(now: Optional[datetime] = None):
    """The SESSION date the live snapshot belongs to: today in ET when the
    market trades today, otherwise the most recent day it did.

    The push paths hand `sweep_read` the ET date of the pass
    (`demand_alerts.py:812`) and never run on a closed day (the holiday gate),
    so they are always on a session. A board is read any day, and without a
    date `with_session_bar` defaults to the calendar today: on a Saturday it
    appends Friday's snapshot AGAIN as a synthetic Saturday bar instead of
    merging it into Friday's row (critique m7, 2026-09-15). The calendar is
    the shipped one — `market_hours.reminder.is_market_day`, weekends and the
    holiday list — never a second copy of it here.
    """
    et = (now or datetime.now(ET)).astimezone(ET)
    try:
        from market_hours.reminder import is_market_day
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: market calendar unavailable: %s", exc)
        return et.date()
    from datetime import timedelta
    # A loop guard, not a rule: the longest closure on the shipped calendar is
    # a long weekend. Out of guesses -> the calendar date, today's behaviour.
    for back in range(0, 8):
        d = et - timedelta(days=back)
        if is_market_day(d):
            return d.date()
    return et.date()


def attach_enterable(tiles: list, kind: str = "demand", *,
                     live: Optional[dict] = None, docs: Optional[dict] = None) -> int:
    """Fill `tile['enterable']` (the whole read) and `_m['enterable']` (rank).

    THE PRINT IT READS (spec 2026-09-15, B3). The 🧨 chip keys on the CLOSED
    scan print by his own call; this read does NOT inherit that choice. An
    "enterable" verdict on yesterday's close would call a name READY that swept
    its floor this morning, so every input comes from the LIVE snapshot
    `attach_live_now` already fetched — the print, the session low, the day
    change and the previous close, the same four fields the phone gates on.
    With no live row the read falls back to the scan print and SAYS SO
    (`print.source == "scan"`), never silently.

    THE DATE. The floor read is dated with `_session_day()` — the session the
    snapshot print belongs to — so on a closed day the board merges that print
    into the last real session instead of inventing a bar for it (m7).

    ONE `zone_store.load_latest` for the shown tiles, then a pure per-tile
    read. Idempotent by KEY PRESENCE (None is a real answer). Fails OPEN and
    SILENT and NEVER FILTERS: this function only decorates — nothing here drops
    a tile, and the hiding is the frontend's visible, reversible filter.
    Returns how many tiles came back with a read.
    """
    todo = [t for t in tiles if isinstance(t, dict) and t.get("symbol")
            and "enterable" not in t]
    if not todo:
        return 0
    try:
        from supply_demand import enterable as EN
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: enterable unavailable: %s", exc)
        return 0

    k = str(kind or EN.KIND_DEMAND)
    # An n/a tab has no demand read to make: every tile gets the same honest
    # "this tab is not demand reversals" answer and the store is never touched.
    if k == EN.KIND_NA:
        for t in todo:
            t["enterable"] = EN.read(doc=None, px=_explosive_px(t), kind=EN.KIND_NA,
                                     symbol=str(t["symbol"]).upper())
            m = t.get("_m")
            if isinstance(m, dict):
                m["enterable"] = None
        return 0

    # `docs` (2026-09-29, the 🏎️ Dual Momentum builder): a caller that already
    # holds the docs passes them, so its own zone read and this gate read can
    # never be two different store generations. None = today's path exactly —
    # ONE store read here, which every other caller still takes.
    if docs is None:
        syms = [str(t["symbol"]).upper() for t in todo]
        try:
            from supply_demand import zone_store
            _day, docs = zone_store.load_latest(syms)
        except Exception as exc:                                # noqa: BLE001
            log.warning("chart-maps: zone_store read failed for enterable: %s", exc)
            docs = {}
    docs = docs if isinstance(docs, dict) else {}

    done = 0
    session_day = _session_day()          # the date the snapshot's print belongs to
    for t in todo:
        sym = str(t["symbol"]).upper()
        snap = (live or {}).get(sym) or {}
        px, src = _snapshot_print(snap), "live"
        if px is None:
            px, src = _explosive_px(t), "scan"
        doc = docs.get(sym) or {}
        prev = _f(snap.get("prev_day_close"))
        if prev is None:
            prev = _f(doc.get("prev_close"))
        try:
            read = EN.read(doc=doc, px=px, day_low=_f(snap.get("low")),
                           prev_close=prev, change_pct=_f(snap.get("change_pct")),
                           kind=k, symbol=sym, print_source=src, day=session_day)
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: enterable read %s failed: %s", sym, exc)
            read = None
        t["enterable"] = read
        m = t.get("_m")
        if isinstance(m, dict):
            m["enterable"] = EN.VERDICT_RANK.get((read or {}).get("verdict"))
        if read is not None:
            done += 1
    return done


BAND_STRUCTURE_SORT_UNAVAILABLE = ("No band read for these names — the board "
                                   "is showing its default order.")
BAND_STRUCTURE_STAT_KEY = "Bands"


def band_structure_sort_na() -> str:
    """The n/a sentence for the sort dropdown, with the CATEGORY LIST built
    from `band_structure.NA_CATEGORIES` rather than typed a second time.

    It was prose in three places (the module, this file and the doc) and they
    had already drifted — so the list has one home and this sentence quotes it.
    Imported lazily for the same reason every other `band_structure` use in
    this file is (the module reaches `zone_edge`, which reaches the scan side);
    a module that will not import falls back to the sentence without the list
    rather than raising inside a board render.
    """
    try:
        from supply_demand import band_structure as BS
        cats = str(BS.NA_CATEGORIES or "")
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: band structure categories unavailable: %s", exc)
        cats = ""
    return ("This tab's rows are not price-structure bands%s, so there is no "
            "ceiling or floor to rank — the board is showing its default "
            "order." % ((" (%s)" % cats) if cats else ""))


def _caps_for_band_note(symbols) -> dict:
    """{SYM: market cap or None} for the 🪜 no-read sentence, from the WEEKLY
    shares cache ONLY.

    IT LIVES HERE, not in `bounce_room`, and that is a boundary not a
    preference: `test_bounce_room_stays_in_S_D_scope` forbids that module from
    importing `catalysts` / `sepa.volume_movers`, and writing a second cap
    reader inside it to get around that is the parallel implementation the
    one-engine rule exists to stop. So the engine (`promo_circuit.
    market_caps_for`, the same one the demand / zone-edge cap gates use) is
    called from the tile path — the path that carries 📁 My holdings and
    Support Levels, where the false "arrives on the next refresh" was served —
    and the wording stays single and shared in `bounce_room`.

    `cap=0` cuts off `market_caps_for`'s provider tail: this runs on a render,
    and a render may never become one network call per symbol. No price map
    either — the cached `market_cap` field is the whole answer here. Fails
    open to {} (every name unknown -> the neutral sentence).
    """
    syms = [str(s).upper() for s in (symbols or []) if s]
    if not syms:
        return {}
    try:
        from catalysts.promo_circuit import market_caps_for
        return market_caps_for(syms, {}, cap=0) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: cap read for the band note failed: %s", exc)
        return {}


def band_structure_coverage(tiles: list, kind: str = "demand") -> dict:
    """The TILE-PATH twin of the row boards' `band_structure_coverage`.

    THE SILENT BLANK (critique J2, 2026-09-16), caught on one of HIS OWN
    POSITIONS. `attach_band_structure` sources its bands from
    `zone_store.load_latest` and nothing else, so a name the store has not
    warmed gets `band_structure: None`, the chip renders nothing — and the two
    one-chart surfaces (Support Levels, 📁 My holdings) printed no reason at
    all, because the served coverage note existed only on the row-board
    payload. Demonstrated on BTBT, which he owns: the ten row boards served him
    the read (`bounce_room` builds the doc on demand) and his own holdings tab
    showed the same name, the same day, with nothing and no reason. A read that
    is absent has to SAY it is absent.

    THE SENTENCE IS THE ROW BOARDS' OWN — `bounce_room.band_structure_no_read_note`,
    imported, never a second wording written for this path. Two sentences for
    one fact is how the two surfaces drifted apart in the first place. It is
    BUILT from the shown symbols' market caps against `zone_store.MIN_CAP_USD`
    (critique 5, BLOCKING): on 📁 My holdings this line is about a position he
    owns, and BTBT sits under that floor, so "arrives on the next refresh"
    would be a promise the store can never keep. Unknown cap -> the neutral
    sentence; nothing here decides the case from anything it cannot see.

    Served on the SAME rule the row path uses (there are tiles and not one came
    back with a read) and NEVER on an n/a tab, which already carries
    `band_structure.NA_TEXT` — two contradicting sentences about one tab is the
    same bug wearing the other face.

    Fails OPEN and SILENT like every other decoration here: a counts-only dict
    with `note: None` is a worse answer than a board that 500s is a trade.
    """
    shown = [t for t in (tiles or []) if isinstance(t, dict)]
    n = sum(1 for t in shown
            if (t.get("band_structure") or {}).get("applicable") is True)
    note = None
    try:
        from supply_demand import bounce_room as BR
        from supply_demand import enterable as EN
        if shown and n == 0 and str(kind or "") != EN.KIND_NA:
            syms = [t.get("symbol") for t in shown if t.get("symbol")]
            note = BR.band_structure_no_read_note(
                syms, caps=_caps_for_band_note(syms))
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: band structure coverage note unavailable: %s", exc)
    return {"tiles_with_read": n, "tiles_without_read": len(shown) - n,
            "note": note}


def attach_band_structure(tiles: list, kind: str = "demand", *,
                          live: Optional[dict] = None) -> int:
    """Fill `tile['band_structure']` (the whole read) and append the stat.

    THE PRINT IT READS. The LIVE snapshot `attach_live_now` already fetched —
    the same choice the 🎯 read made and the opposite of the 🧨 chip's. A
    ceiling "0.5% up" measured off yesterday's close is the wrong number for a
    name that has already traded into the band this morning, and the whole
    point of this read is how far the print is from the two walls around it.
    With no live row it falls back to the scan print, the same way.

    ONE `zone_store.load_latest` for the shown tiles, then a pure per-tile
    read. Idempotent by KEY PRESENCE (None is a real answer here). Fails OPEN
    and SILENT and NEVER FILTERS: it decorates and it orders, and a board that
    500s because a study module moved would be a far worse trade than a board
    with no stat. Returns how many tiles came back with a read.
    """
    todo = [t for t in tiles if isinstance(t, dict) and t.get("symbol")
            and "band_structure" not in t]
    if not todo:
        return 0
    try:
        from supply_demand import band_structure as BS
        from supply_demand import enterable as EN
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: band structure unavailable: %s", exc)
        return 0

    k = str(kind or EN.KIND_DEMAND)
    # An n/a tab has no band read to make: every tile gets the same honest
    # answer and the store is never touched.
    if k == EN.KIND_NA:
        for t in todo:
            t["band_structure"] = BS.read(doc=None, px=None, kind=EN.KIND_NA,
                                          symbol=str(t["symbol"]).upper())
        return 0

    syms = [str(t["symbol"]).upper() for t in todo]
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("chart-maps: zone_store read failed for band structure: %s", exc)
        docs = {}

    done = 0
    for t in todo:
        sym = str(t["symbol"]).upper()
        snap = (live or {}).get(sym) or {}
        # WHICH PRINT, said out loud — the same two words and the same
        # fallback the 🎯 read above carries (`print_source=src`). Outside the
        # session there is no live row and every distance in this read is
        # measured off the stored close; a surface that says "live print" over
        # that number is claiming something the board never had.
        px, src = _snapshot_print(snap), "live"
        if px is None:
            px, src = _explosive_px(t), "scan"
        try:
            read = BS.read(doc=docs.get(sym), px=px, kind=k, symbol=sym,
                           print_source=src)
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: band structure read %s failed: %s", sym, exc)
            read = None
        t["band_structure"] = read
        stat = (read or {}).get("stat")
        if stat and read.get("applicable"):
            stats = t.setdefault("stats", [])
            if isinstance(stats, list) and not any(
                    isinstance(s, dict) and s.get("k") == BAND_STRUCTURE_STAT_KEY
                    for s in stats):
                stats.append({"k": BAND_STRUCTURE_STAT_KEY, "v": stat})
        if read is not None:
            done += 1
    return done


def _band_structure_sort(tiles: list, kind: str = "demand") -> Optional[str]:
    """Order the SHOWN tiles by the one band-structure key. Returns the honest
    note when the tab has no band read at all (n/a: never a fake ordering, the
    🎯 precedent) or when not one tile on the board came back with a read — a
    sort over an all-null column returns the default order, which LOOKS like a
    working sort and is not one."""
    try:
        from supply_demand import band_structure as BS
        from supply_demand import enterable as EN
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: band structure sort unavailable: %s", exc)
        return BAND_STRUCTURE_SORT_UNAVAILABLE
    if str(kind or "") == EN.KIND_NA:
        return band_structure_sort_na()
    tiles.sort(key=lambda t: BS.band_structure_key(t.get("band_structure"),
                                                   t.get("symbol") or ""))
    if all((t.get("band_structure") or {}).get("applicable") is not True
           for t in tiles):
        return BAND_STRUCTURE_SORT_UNAVAILABLE
    return None


def _explosive_sort(tiles: list) -> Optional[str]:
    """Order ALL tiles by the one ordering key. Returns the honest note when
    not a single tile on the board has a read (a sort over an all-null column
    returns the default order, which LOOKS like a working sort and is not one —
    the same lesson the retail-imbalance sort taught)."""
    try:
        from supply_demand import explosive
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: explosive sort unavailable: %s", exc)
        return EXPLOSIVE_SORT_UNAVAILABLE
    tiles.sort(key=lambda t: explosive.explosive_key(t.get("explosive"),
                                                     t.get("symbol") or ""))
    if all(t.get("explosive") is None for t in tiles):
        return EXPLOSIVE_SORT_UNAVAILABLE
    return None


DWELL_STAT_KEY = "On board"
DWELL_NEW_TEXT = "🆕 new today"


def _dwell_month(day: str) -> str:
    """'2026-09-05' -> 'Sep 5'. Sliced, never parsed into a datetime — the
    stamps are already ET and a Date conversion would shift them a day."""
    m = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    try:
        y, mo, d = str(day)[:10].split("-")
        return f"{m[int(mo) - 1]} {int(d)}"
    except Exception:
        return str(day)[:10]


def dwell_text(appearances, first_seen) -> Optional[str]:
    """The badge line. PURE, so a test can pin the wording."""
    try:
        n = int(appearances)
    except Exception:
        return None
    if n < 1:
        return None
    if n == 1:
        return DWELL_NEW_TEXT
    since = _dwell_month(first_seen) if first_seen else ""
    return f"📌 {n} board days" + (f" · since {since}" if since else "")


def _dwell_decor(tiles: list) -> int:
    """Tag how long each name has been sitting in its demand band.

    Ajay 2026-09-09: *"May be tag them to say they are in demand zone for 3 days
    or so... Cuz I have seen some stocks sitting there"*.

    The count is `demand_episodes.appearances` — board days inside ONE continuous
    episode; `demand_history` closes an episode after a gap, so a name that left
    and came back reads as new again, which is the honest read. It is a COUNT OF
    BOARD DAYS, not calendar days: a name first seen Aug 26 with 13 appearances
    sat through 13 scans, not 14 days.

    Tone is `muted` for every tier ON PURPOSE. Nothing has measured whether a
    long sit is good or bad, and colouring it green or amber would put a verdict
    on his screen that this app has not earned.

    Only the demand-family tabs call this — `demand_episodes` is written from
    the Back in Demand board (`demand_history.record_board`), so the count is
    meaningless on a VCP or topping tile.
    """
    syms = [t.get("symbol") for t in tiles if t.get("symbol")]
    if not syms:
        return 0
    try:
        from supply_demand import demand_history as DH
        db = DH._db()
        if db is None:
            return 0
        cur = db[DH.EPISODES_COLL].find(
            {"symbol": {"$in": syms}},
            {"symbol": 1, "appearances": 1, "first_seen": 1, "last_seen": 1, "_id": 0})
        best: dict = {}
        for ep in cur:
            sym = ep.get("symbol")
            prev = best.get(sym)
            if prev is None or str(ep.get("last_seen") or "") > str(prev.get("last_seen") or ""):
                best[sym] = ep
    except Exception as exc:                                   # noqa: BLE001
        log.debug("chart_maps: dwell decor unavailable: %s", exc)
        return 0
    n = 0
    for t in tiles:
        ep = best.get(t.get("symbol"))
        if not ep:
            continue
        txt = dwell_text(ep.get("appearances"), ep.get("first_seen"))
        if not txt:
            continue
        t.setdefault("badges", []).append({"text": txt, "tone": "muted"})
        t.setdefault("stats", []).append(
            {"k": DWELL_STAT_KEY, "v": f"{int(ep['appearances'])}d"})
        n += 1
    return n


# Ajay 2026-09-09: "Also add falling knife indicator to the alerts if they are
# true so I know not to buy them."
#
# The PHONE already refuses a knife (alert_gates.knife_gate), so a knife can
# only ever reach him by way of a BOARD — which is exactly where he browses for
# something to buy. The flag is the row's own `is_knife`, computed by
# demand_reentry from sd_liquidity.is_falling_knife: swing lows stepping DOWN
# AND a falling 50-day, both required, neutral price structure, no book.
KNIFE_BADGE_TEXT = "\U0001F52A falling knife"
KNIFE_STAT_KEY = "Knife"

# Stop hunt vs break, on the band the tile is about (Ajay 2026-09-09).
SWEPT_BADGE_TEXT = "\U0001F3AF swept the stops"
BROKEN_BADGE_TEXT = "\U0001F52A band broken"


def _knife_decor(tiles: list) -> int:
    """Flag every tile whose daily structure is a falling knife.

    Tone is `warn`, not `muted`: unlike the dwell tag this one HAS been
    measured — on 2026-09-09, 32% of his own demand pushes were on names whose
    swing lows were stepping down under a falling 50-day, CASY among them.

    Reads the row's precomputed `_knife`; a tile whose source never supplied it
    is left alone rather than having prices reloaded per tile."""
    n = 0
    for t in tiles:
        if t.get("_knife") is not True:
            continue
        t.setdefault("badges", []).append({"text": KNIFE_BADGE_TEXT, "tone": "warn"})
        t.setdefault("stats", []).append({"k": KNIFE_STAT_KEY, "v": "yes"})
        n += 1
    return n


def _sweep_decor(tiles: list) -> int:
    """Say which kind of dip put the name here.

    Ajay 2026-09-09: "bullish stocks that got in to demand zone .. where
    Institutions hunt for stop losses .. I been catching some falling knives".
    The two look identical on a board until you ask whether price CLOSED back
    above the floor:

        swept   pierced the floor and reclaimed it   -> the setup he wants
        broken  pierced and stayed under             -> the knife he keeps buying
        intact  never pierced                        -> nothing to say

    Measured 2026-09-09 on the live board: of 102 names past bouncing + room +
    proximity, 37% swept, 32% intact and 30% BROKEN — and two of the broken ones
    cleared every gate the phone had."""
    n = 0
    for t in tiles:
        st = t.get("_sweep")
        if st == "swept":
            t.setdefault("badges", []).append({"text": SWEPT_BADGE_TEXT, "tone": "good"})
        elif st == "broken":
            t.setdefault("badges", []).append({"text": BROKEN_BADGE_TEXT, "tone": "warn"})
        else:
            continue
        t.setdefault("stats", []).append({"k": "Band", "v": st})
        n += 1
    return n


def _heat_decor(tiles: list) -> int:
    """Is the money coming into this name's group, or leaving it?

    Ajay 2026-09-09: "What we are looking for hot sectors in demand zone ...
    Becuz when money is moved from a sector its just sitting there stock is not
    reversing quick."

    CONTEXT, NEVER A GATE, AND THE MEASUREMENT SAYS WHY. Replayed over 50,191
    demand-zone arrivals on 192 dates (studies/sector_heat_study.py):

        arm       n        win%    stop%
        ALL     50,191     22.8    76.6
        hot     12,507     22.4    76.9
        cold    20,091     23.2    76.3

    Hot is -0.57pp on win rate, 95% [-1.87, +0.71] — flat. And his SPEED claim
    measures BACKWARDS: at the 5-session clock cold wins 30.8% against hot's
    28.3%, -2.55pp with a 95% interval of [-4.48, -0.65] that excludes zero,
    and the gap shrinks monotonically to -0.33pp by 60 sessions. A name falling
    into demand while its group is hot is falling AGAINST its group; one
    falling with a cold group is riding a group drawdown that mean-reverts.

    So the badge tells him where the money is — which is what he asked for and
    is worth knowing — and nothing in the app is allowed to trade on it.
    """
    n = 0
    for t in tiles:
        b = t.get("_heat_badge")
        if not b:
            continue
        t.setdefault("badges", []).append(b)
        h = t.get("_heat") or {}
        if h.get("group"):
            # PRINT THE WINDOW THE BADGE IS TONED BY. This printed rel_21d
            # beside a badge computed on the week, so a tile could read
            # "🔥 hot sector Aerospace & Defense" next to "Sector flow
            # Aerospace & Defense -11.9%" — the exact inversion Ajay reported
            # on 2026-09-10. And `or 0.0` fabricated a flat "+0.0%" for a
            # group with no 21-day leg at all, which only became reachable
            # once the tone stopped requiring one.
            from rotation import heat as _RH
            v = h.get(_RH.HEAT_KEY)
            if isinstance(v, (int, float)):
                t.setdefault("stats", []).append(
                    {"k": "Sector flow (%s)" % _RH.HEAT_WINDOW,
                     "v": "%s %+.1f%%" % (h["group"], v)})
        n += 1
    return n


def heat_index():
    """The rotation heat index for this board pass, or None.

    Read-only: it takes the map the SCAN already persisted and never builds one
    inline. A cold build measured 29.5s and a board must not wait on a badge.
    """
    try:
        from supply_demand import bullish_context as BC
        return BC._rotation_index(allow_build=False)
    except Exception as exc:                                # pragma: no cover
        log.debug("chart maps: rotation heat unavailable: %s", exc)
        return None


def attach_heat(tiles: list) -> int:
    """Stamp `_heat` / `_heat_badge` on every tile. Never raises; a tile with
    no read simply carries none."""
    if not tiles:
        return 0
    idx = heat_index()
    if not idx:
        return 0
    try:
        from rotation import heat as RH
        from supply_demand import bullish_context as BC
    except Exception:                                       # pragma: no cover
        return 0
    n = 0
    for t in tiles:
        sym = str(t.get("symbol") or "").upper()
        if not sym:
            continue
        try:
            sec, ind = BC._labels_for(sym)
            h = RH.read(sym, idx, sector=sec, industry=ind)
        except Exception:                                   # pragma: no cover
            continue
        if not h:
            continue
        t["_heat"] = h
        t["_heat_badge"] = RH.badge(h)
        n += 1
    return n


def attach_tape(rows: list, budget_sec: float = TAPE_BUDGET_SEC) -> int:
    """Pull each row's intraday tape for venue + retail detail, in place.

    Returns how many rows actually got data.

    This is the ONLY way to answer "retail imbalance" or "off-exchange %" — a
    daily bar carries one consolidated volume number and no venue breakdown at
    all. `sepa.scanner` rows have no `venues`/`retail` key whatsoever (checked
    2026-08-17), so without this the three tape sorts would rank a column that
    is null for every row and silently return the default order.

    Concurrent and time-boxed, reusing demand_reentry's own worker so the two
    surfaces cannot disagree about what "retail" or "dark" means. Rows that miss
    the budget are left without detail rather than holding up the response —
    they sort last, and the caller reports the count so the UI can say so.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from datetime import date as _d
    import time as _time

    if not rows:
        return 0
    try:
        from orderflow import darkpool, quotes as quotes_mod, retail as retail_mod, tape as tape_mod
        from supply_demand.demand_reentry import _enrich_one
    except Exception as exc:
        log.warning("chart-maps: tape enrichment unavailable: %s", exc)
        return 0

    t0 = _time.time()
    done = 0
    try:
        with ThreadPoolExecutor(max_workers=TAPE_WORKERS) as pool:
            futures = {pool.submit(_enrich_one, r, tape_mod, quotes_mod,
                                   darkpool, retail_mod, _d): r for r in rows}
            for fut in as_completed(futures, timeout=budget_sec + 5):
                if _time.time() - t0 > budget_sec:
                    break
                row = futures[fut]
                try:
                    got = fut.result()
                except Exception:
                    continue
                if not got:
                    continue
                row["venues"] = got.get("venues") or {}
                row["retail"] = got.get("retail") or {}
                done += 1
    except Exception as exc:
        log.debug("chart-maps: tape enrichment ended early: %s", exc)
    return done


def _sort_key(tile: dict, themes_first: bool, sort: str = DEFAULT_SORT):
    """Theme names lead when asked (Ajay's standing rule that any board leads
    with the AI-ecosystem winners), ordered BETWEEN themes by his stated
    priority — space, quantum, semis, optical, robotics, infra, nuclear — then
    the tab's own metric descending.

    Before 2026-08-16 this was binary (theme / no theme), so the board could
    answer "is this a theme name?" but never "which theme leads?".

    An explicit metric REPLACES the theme ranking rather than tie-breaking
    inside it — picking "Today's volume" and still getting space names first
    would not be a volume sort. A tile with no value for the chosen metric goes
    last, never first: missing data must not masquerade as a top result. The
    tab's own score breaks ties so the order stays stable.

    A POST-CUT sort (`POST_CUT_SORTS`, the 🪜 band-structure key) is not an
    explicit metric here: its read does not exist until after the cut, so this
    function must leave the default ranking — and therefore WHICH tiles reach
    the page — exactly as it found it.
    """
    if is_explicit_sort(sort):
        v = (tile.get("_m") or {}).get(sort)
        return (0 if v is not None else 1, -(v or 0.0), -(tile.get("_score") or 0.0))
    rank = _theme_rank(tile.get("theme")) if themes_first else 1
    return (rank, -(tile.get("_score") or 0.0), 0.0)


# Spare tiles fetched beyond `limit`, to cover symbols whose price frame turns
# out to be missing or too short to chart.
BAR_BUFFER = 6
BAR_WORKERS = 8

# Most tiles any single theme may occupy on one board.
#
# Ordering alone is not enough once the rosters are this big: space + quantum +
# ai_semis is 33 names, so on a strong day for one theme the top-priority
# roster could take all 24 slots and Ajay would never see the optical or
# robotics setups he explicitly asked to watch. The cap keeps the board a
# STUDY surface — a spread of what is working — rather than a single-sector
# feed. Priority still decides who leads and who gets cut when slots run out.
MAX_PER_THEME = 6


def _spread(tiles: list[dict], limit: int) -> list[dict]:
    """Apply MAX_PER_THEME, keeping overflow as a tail in case slots remain.

    Overflow is not discarded: if the capped set cannot fill `limit` (a quiet
    day, or one theme is the only thing setting up), the best of the overflow
    is appended in rank order rather than showing a half-empty board. PURE.
    """
    kept: list[dict] = []
    spill: list[dict] = []
    seen: dict[str, int] = {}
    for t in tiles:
        theme = t.get("theme")
        if not theme:
            kept.append(t)
            continue
        n = seen.get(theme, 0)
        if n < MAX_PER_THEME:
            seen[theme] = n + 1
            kept.append(t)
        else:
            spill.append(t)
    return kept + spill


def _finish(tiles: list[dict], limit: int, themes_first: bool, days: int,
            sort: str = DEFAULT_SORT,
            min_tier: str = DEFAULT_MIN_TIER,
            snaps: Optional[dict] = None,
            frames: Optional[dict] = None) -> tuple[list[dict], dict]:
    """Rank on metadata, THEN load bars for only the tiles that will be shown.

    Ordering matters for latency, not just tidiness. Ranking after fetching
    meant loading price frames for every match — 265 names to display 24. On a
    cold price cache that is minutes, and minutes is a 524. Sorting first caps
    the work at `limit + BAR_BUFFER` frames regardless of how many matched.

    `snaps` (2026-09-21): a raw `prices.bulk_snapshot` map the BUILDER already
    fetched for its pool. `None` — the shape 13 of the 14 call sites use —
    leaves the bar attach to make its own single bulk call. That is why the
    two branches below are written out rather than collapsed into one call
    with a kwarg: the two-argument shape stays literally in this source, which
    is what the ordering pin and three long-standing 2-arg stubs read.

    `frames` (2026-12-20, the 📈 Golden Cross tab) is a `{SYM: frame}` map the
    builder ALREADY read (one `_burst_frames` find) and is handed straight on
    to the bar attach as its only bar source — no `load_prices`, so no TTL
    refusal, no provider fetch and no cache write on a GET. It is a THIRD
    branch written out on its own; `None` (every other tab) takes exactly the
    two existing branches, call for call.
    """
    explicit = is_explicit_sort(sort)          # POST_CUT_SORTS are NOT explicit

    # 1 — the liquidity floor, before anything else. Ajay 2026-08-17: "we want
    # to make that average turn over is high for these". Dropping here rather
    # than filtering the finished board means the limit is filled with names
    # that CLEAR the floor instead of leaving gaps where thin names were cut.
    kept = [t for t in tiles if passes_liquidity((t.get("_m") or {}).get("avg_turnover"),
                                                 min_tier)]
    dropped_thin = len(tiles) - len(kept)
    tiles = kept

    # 1b — the 🧨 read, on EVERY request regardless of `sort`: the chip renders
    # on every tab and a second request for it would be a second fan-out over
    # the same store. After the floor, so the read is never computed for a tile
    # that is about to be dropped.
    #
    # WHICH PRINT IT KEYS ON (accepted 2026-09-15, his call to change): the
    # tile's `last_price` / `last_close` — the CLOSED scan print. `attach_live_now`
    # runs later, in `board()`, and moves the tile's `now` line to the live
    # (pre/post included) print; it does not re-run this read. So intraday the
    # tile path can read one band state while the bounce-room ROW path — which
    # keys on the live snapshot — reads another. Ranking on the live tape here
    # would mean a second fan-out (`bulk_live_prices` before the floor) and an
    # ordering that changes under him while he reads the board; the chip's
    # tooltip says "closed-bar read" for exactly this reason.
    # `test_the_tile_read_keys_on_the_SCAN_print_not_the_live_one` pins it.
    attach_explosive(tiles)

    tiles.sort(key=lambda t: _sort_key(t, themes_first, sort))

    # 2 — the tape pull, for the three sorts a daily bar cannot answer.
    #
    # Enriching every match is not affordable (one tape + NBBO fetch per symbol,
    # hundreds of matches). So the pool is the top TAPE_POOL_MULT * limit by the
    # ORDINARY ranking, enriched, then re-sorted by the tape metric. That is a
    # real limit and it is the same one the demand page has — it enriches its
    # top 15 by R:R — but it must be SAID rather than implied, so the count goes
    # back to the caller and onto the page.
    tape_pool = 0
    tape_enriched = 0
    sort_unavailable = None
    if sort in TAPE_SORTS:
        pool = tiles[:min(len(tiles), max(limit, limit * TAPE_POOL_MULT))]
        tape_pool = len(pool)
        tape_enriched = attach_tape(pool)
        for t in pool:
            t["_m"] = tile_metrics(t)          # re-read now that venues/retail exist
        pool.sort(key=lambda t: _sort_key(t, themes_first, sort))
        tiles = pool + tiles[len(pool):]

        # Did the chosen column actually come back with anything? "Retail
        # imbalance" cannot be answered outside a live session at all: signing a
        # retail print buy-vs-sell needs the NBBO, and orderflow.retail refuses
        # to guess — "Retail prints identified but unsigned; sub-penny signing
        # mis-signs 28% of trades". Measured off-session on USB: dark_pct 16.3
        # and retail_pct 2.3 both present, imbalance_pct null.
        #
        # A sort over an all-null column returns the default order, which looks
        # like a working sort and is not one. Say so instead.
        have = sum(1 for t in pool if (t.get("_m") or {}).get(sort) is not None)
        if not have:
            sort_unavailable = (
                "Retail buys and sells cannot be told apart without live NBBO "
                "quotes, so this ranking is unavailable outside market hours — "
                "the board is showing its default order."
                if sort == "retailimb" else
                "No data for this ranking in the last session — the board is "
                "showing its default order.")

    # 2b — the velocity sort needs the per-symbol share count, which is a
    # reference lookup, not a scan field. Same pool discipline as the tape
    # sorts, same honest fallback when the column comes back empty.
    if sort == "velocity":
        pool = tiles[:min(len(tiles), max(limit, limit * TAPE_POOL_MULT))]
        attach_velocity(pool)
        pool.sort(key=lambda t: _sort_key(t, themes_first, sort))
        tiles = pool + tiles[len(pool):]
        if not any((t.get("_m") or {}).get("velocity") is not None for t in pool):
            sort_unavailable = ("Share counts unavailable right now — the board "
                                "is showing its default order.")

    # 2c — the 🧨 ordering, over ALL tiles, BEFORE the bar fetch. Deliberately
    # not the TAPE_POOL_MULT pool the two sorts above use: they pay a network
    # lookup per name and must cap; this one is already attached for free, so
    # capping it would make "🧨 first" mean "🧨 first among the default top N"
    # without saying so. `_spread` below cannot re-order it either — an
    # explicit sort skips the per-theme cap by construction.
    if sort == "explosive":
        sort_unavailable = _explosive_sort(tiles) or sort_unavailable

    # 3 — the per-theme cap keeps the board a SPREAD, which is the right default
    # for a study surface. But it fights an explicit ranking: capping a volume
    # sort would silently drop the 7th-highest-volume name for being in a
    # popular theme, and the board would no longer be what the dropdown says.
    if themes_first and not explicit:
        tiles = _spread(tiles, limit)

    short = tiles[:limit + BAR_BUFFER]
    if frames is not None:
        _attach_bars(short, days, snaps=snaps, frames=frames)
    elif snaps is None:
        _attach_bars(short, days)
    else:
        _attach_bars(short, days, snaps=snaps)
    out = [t for t in short if t.get("bars")][:limit]
    # Velocity stat + 🐆/🐘 badge on every SHOWN tile that has the inputs —
    # the "can it actually run" read (Ajay 2026-08-25, AVGO). Only ~24 cached
    # lookups; a cold miss inside the budget just leaves the tile undecorated.
    attach_velocity(out)
    _velocity_decor(out)
    for t in out:
        t.pop("_score", None)
        t.pop("_bars", None)
        t.pop("_m", None)
        t.pop("_flow", None)
        t.pop("venues", None)
        t.pop("retail", None)
    # Returned, not stashed on the function: `board()` runs inside
    # asyncio.to_thread and two concurrent requests would clobber a module-level
    # slot, handing one caller the other's counts.
    return out, {"dropped_thin": dropped_thin, "min_tier": min_tier,
                 "tape_pool": tape_pool, "tape_enriched": tape_enriched,
                 "sort_unavailable": sort_unavailable}


def _attach_bars(tiles: list[dict], days: int, snaps: Optional[dict] = None,
                 frames: Optional[dict] = None) -> None:
    """Fill `bars` on each tile, concurrently. Mutates in place.

    Time-boxed by the pool rather than per-task: every miss simply leaves
    `bars` empty and the tile is dropped, so a slow or delisted name costs one
    empty slot instead of the whole board.

    ONE live-quote call per request (2026-09-21). Every worker used to run its
    own `prices.bulk_snapshot([sym])` inside `with_today_bar` — 80 TLS
    handshakes across 8 threads, invisible to cProfile because they run off
    the profiled thread. `snaps` is the builder's already-fetched map; without
    one this fetches it here, once, for the tiles it is about to load. Either
    way the workers get a dict (possibly `{}`) and never open a connection.

    `frames` (2026-12-18, the SEPA card charts) is `{SYM: frame}` the caller
    ALREADY read (one `_burst_frames` find). When given it is the ONLY bar
    source: a tile whose symbol it holds is drawn with `bars_for(...,
    frame=frames[SYM])`; a tile whose symbol it lacks gets `bars = []` and
    `bars_for` is not called. `None` calls `bars_for` with exactly the
    keywords it always had (no `frame` key — test stubs have fixed signatures).
    """
    if not tiles:
        return
    from concurrent.futures import ThreadPoolExecutor

    if snaps is None:
        snaps = _bulk_snaps([t.get("symbol") for t in tiles])

    def _one(t: dict):
        spec = t.get("_bars") or {}
        frame: list = []
        kw = {}
        if frames is not None:
            held = frames.get(str(t.get("symbol") or "").strip().upper())
            if held is None:
                t["bars"] = []          # not in the caller's read: no load, no fetch
                return
            kw["frame"] = held
        try:
            t["bars"] = bars_for(t["symbol"],
                                 days=spec.get("days") or days,
                                 around=spec.get("around"),
                                 pad_after=spec.get("pad_after", 25),
                                 snap=_snap_for(snaps, t["symbol"]),
                                 frame_out=frame, **kw)
        except Exception as exc:
            log.debug("chart-maps: bars %s failed: %s", t.get("symbol"), exc)
            t["bars"] = []
        # The moving averages, on EVERY tile board (Ajay 2026-09-23). Unlike
        # the study overlays — fetched only when their box is ticked — an MA
        # is a plain chart primitive he asked to see on "our charts", so it
        # rides the bar load that every board already does. No second frame
        # read, no snapshot call, no threshold: the frame is already here.
        if frame:
            _ma_curves(t, frame[0])
            # 📈 an extra average on ONE tab only (the 50 SMA on Golden Cross,
            # 2026-12-20) — the tile's own spec asks; every other tile has none.
            extra = spec.get("extra_ma")
            if extra:
                _ma_extra_curves(t, frame[0], extra)
            # EMA 9 / 21 / 50 (2026-12-28): the ones this tile's `curves` lack,
            # on their own key. Last, and it never writes into `curves`.
            EO.attach(t, frame[0])

    with ThreadPoolExecutor(max_workers=BAR_WORKERS) as pool:
        list(pool.map(_one, tiles))


# ---------------------------------------------------------------------------
# tab 1 — strong VCP
# ---------------------------------------------------------------------------
def strong_vcp_reject(row: dict) -> Optional[str]:
    """Why this chart is NOT a Minervini VCP setup, or None if it qualifies.

    Returns the REASON rather than a bool so the rejection is inspectable and
    testable — "AVGO fails on rs_rank" beats "AVGO returned False".

    WHY THIS GOT STRICTER (Ajay 2026-08-16, looking at AVGO on the board):
    "our SEPA VCP has a problem.. We are not differentiating between Institution
    selling vs not selling.. Its not stage 2 now. Make sure it also has a base
    formed not institutions selling."

    He was right. The first version asked only two questions — is the setup
    named VCP, and is the base tight — and AVGO passed both while failing
    almost everything the book actually requires:

        is_candidate    False   (trend template not met)
        rs_rank         43      (book wants >= 70, "preferably in the 90s")
        base_count      6       (is_avoid_stage True)
        up/down vol     0.91    (more volume on down days than up)
        accumulation    False

    THE GATES, each with its source
    -------------------------------
    1. Trend Template FIRST. "Stocks must first meet my Trend Template to be
       considered a potential SEPA candidate" — TLSW p.34. That is exactly what
       `is_candidate` encodes (trend.pass_all AND liquidity.liquid, p.79).
    2. RS >= 70. "The relative strength (RS) ranking ... is no less than 70, but
       preferably in the 90s" — TTLAC §6 (ebook p.106) criterion 7; TLSW p.79.
       Carried explicitly as well as via the template, because it is the single
       criterion AVGO failed and it must be visible in the reject reason.
    3. Stage 2 only. "Stage 2 - Advancing phase: accumulation / Stage 3 -
       Topping phase: distribution" — TLSW p.66, TTLAC §6 (ebook p.104).
       Institutions selling IS Stage 3 by definition.
    4. Not a late-stage base. "By the time a fourth or fifth base occurs ... the
       trend is ... definitely in its late stages. By this point, abrupt base
       failures" — TLSW p.81. `base_count.is_avoid_stage` encodes it.
    5. Not under distribution. Stage 2 requires "more up days and up weeks on
       above-average volume than down days and down weeks on above-average
       volume" — TLSW p.71-72. Checked DIRECTLY here, because the coarse
       `accumulation_strength` label reads "neutral" at AVGO's 0.91 ratio.
    6. The base is tight. Contractions "correct less and less from left to
       right on successively lower volume" — TTLAC §6 (ebook p.110).
    """
    setup = row.get("entry_setup") or {}
    if (setup.get("type") or "").upper() != "VCP":
        return "no VCP setup"

    vcp = row.get("vcp") or {}
    t = _num(vcp.get("tightness"))
    if t is None or t < STRONG_TIGHTNESS:
        return f"base not tight enough (tightness {t if t is not None else '—'})"

    # 1 — the template gate, the book's own step one
    if not row.get("is_candidate"):
        return "fails the trend template (not a SEPA qualifier)"

    # 2 — RS floor, stated explicitly
    rs = _num(row.get("rs_rank"))
    if rs is not None and rs < MIN_RS_RANK:
        return f"RS {int(rs)} below {MIN_RS_RANK}"

    # 3 — Stage 2 only
    stage = (row.get("stage") or {}).get("stage")
    if stage is not None and int(stage) != 2:
        return f"stage {stage}, not Stage 2 (advancing/accumulation)"

    # 4 — base count
    bc = row.get("base_count") or {}
    if bc.get("is_avoid_stage") or bc.get("is_late_stage"):
        return f"late-stage base #{bc.get('base_count')}"

    # 5 — institutions must not be net sellers
    vol = row.get("volume") or {}
    ratio = _num(vol.get("up_down_vol_ratio"))
    if ratio is not None and ratio < MIN_UP_DOWN_VOL_RATIO:
        return f"distribution: up/down volume {ratio:.2f}"
    up_d, dn_d = vol.get("up_days_on_avg_vol"), vol.get("dn_days_on_avg_vol")
    if isinstance(up_d, int) and isinstance(dn_d, int) and dn_d > up_d:
        return f"more down days on volume than up ({dn_d} vs {up_d})"
    if (vol.get("accumulation_strength") or "").lower() == "distributing":
        return "volume tape is distributing"
    if row.get("distribution"):
        return "flagged under distribution"

    return None


def _is_strong_vcp(row: dict) -> bool:
    return strong_vcp_reject(row) is None


def vcp_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
              themes_first: bool = THEMES_FIRST_DEFAULT, min_tightness: int = STRONG_TIGHTNESS,
              sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER) -> dict:
    from sepa import scanner

    scan = scanner.load_latest()
    if not scan:
        return {"tiles": [], "note": "no SEPA scan on disk yet — run a scan first"}

    rows = scan.get("all_results") or scan.get("candidates") or []
    picked = []
    for r in rows:
        if not _is_strong_vcp(r):
            continue
        v = r.get("vcp") or {}
        if (_num(v.get("tightness")) or 0) < min_tightness:
            continue
        picked.append(r)

    tiles = []
    for r in picked:
        sym = (r.get("symbol") or "").upper()
        if not sym:
            continue
        v = r.get("vcp") or {}
        setup = r.get("entry_setup") or {}
        base_hi, base_lo = _num(v.get("base_high")), _num(v.get("base_low"))
        pivot = _num(v.get("pivot_buy_price")) or _num(setup.get("pivot"))
        stop = _num(v.get("suggested_stop")) or _num(setup.get("stop"))
        tight = _num(v.get("tightness"))

        bands = []
        if base_hi is not None and base_lo is not None and base_hi > base_lo:
            bands.append({"kind": "base", "lo": base_lo, "hi": base_hi,
                          "label": f"base {v.get('base_bars') or '?'}d"})
        lines = []
        if pivot is not None:
            lines.append({"price": pivot, "label": "PIVOT", "tone": "buy"})
        if stop is not None:
            lines.append({"price": stop, "label": "STOP", "tone": "stop"})

        drivers = [d for d in (v.get("tightness_drivers") or []) if d]
        stats = [{"k": "Tightness", "v": f"{int(tight)}" if tight is not None else "—"},
                 {"k": "Contractions", "v": str(v.get("n_contractions") or "—")},
                 {"k": "Final", "v": (f"{_num(v.get('final_contraction_pct')):.1f}%"
                                      if _num(v.get('final_contraction_pct')) is not None else "—")}]
        rs = _num(r.get("rs_rank"))
        if rs is not None:
            stats.append({"k": "RS", "v": str(int(rs))})

        tiles.append({
            "symbol": sym,
            "name": r.get("name") or _name_for(sym),
            "href": _href(sym, "supply"),
            "bars": [],
            "bands": bands,
            "lines": lines,
            "markers": [],
            "stats": stats,
            "why": " · ".join(drivers) if drivers else "VCP base tightening",
            "theme": _theme(sym),
            "badges": _vcp_badges(r),
            "_score": tight or 0.0,
            "_m": tile_metrics(r),
        })
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    return {"tiles": out, **meta,
            "matched": len(picked),
            "scanned": len(rows),
            "scan_generated_at": scan.get("generated_at")}


def _vcp_badges(row: dict) -> list[dict]:
    """Tier badges. `is_candidate` is the WATCHLIST tier (trend + liquidity,
    p.79), NOT a buy — labelling it 'buyable' is the exact mislabel the
    2026-05-28 book-alignment pass fixed, so the words stay distinct."""
    out = []
    if row.get("is_buyable"):
        out.append({"text": "Buyable", "tone": "good"})
    elif row.get("setup_ready"):
        out.append({"text": "Setup ready", "tone": "warn"})
    elif row.get("is_candidate"):
        out.append({"text": "Qualifier", "tone": "muted"})
    if (row.get("vcp") or {}).get("volume_drying"):
        out.append({"text": "Vol drying", "tone": "good"})
    return out


# ---------------------------------------------------------------------------
# tab 2 — pullbacks into demand
# ---------------------------------------------------------------------------
def _flash_sell_symbols() -> set:
    """Symbols with a SELL-side zone burst today — institutional selling
    evidence for the topping board. Same failure isolation as _flash_symbols."""
    try:
        from orderflow import trade_flash
        evs = trade_flash.today_events().get("events") or []
        return {e["symbol"] for e in evs if e.get("side") == "sell"}
    except Exception:
        return set()


def _flash_symbols() -> set:
    """Symbols with a zone-tied tape burst TODAY (orderflow/trade_flash).

    Failure-isolated: the zone boards must render identically if the flash
    collection is cold, missing, or Mongo is down — a badge is decoration on
    the board, never a dependency of it.
    """
    try:
        from orderflow import trade_flash
        return set(trade_flash.today_events().get("symbols") or [])
    except Exception:
        return set()


def supply_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                 universe: str = "full",
                 themes_first: bool = THEMES_FIRST_DEFAULT,
                 sort: str = DEFAULT_SORT,
                 min_tier: str = DEFAULT_MIN_TIER) -> dict:
    """Into Supply — the inverse of the demand board.

    Ajay 2026-08-20: "Now in inversely give me a tab that are in or about to be
    in supply zones please..."

    Reads `supply_rows` from the SAME `demand_reentry` cache the demand tab
    reads. There is no second scan and no second cache: `scan()` evaluates both
    predicates over one record in one loop, so the two tabs cannot disagree
    about a name's bands, and this tab costs a page load rather than three
    minutes. See `supply_demand/into_supply.py`.

    NO PLAN LINES. The demand tiles draw BUY / STOP / TARGET because there is a
    trade to describe. There is no trade here — this is a caution flag on a name
    running into a lid — and drawing a plan would invent one. The lines are the
    two structural levels and the price between them.
    """
    from supply_demand import demand_reentry as D

    data = D.cached_or_warm(universe, limit=LIMIT_MAX)
    if data.get("warming"):
        return {"tiles": [], "warming": True,
                "universe_key": data.get("universe_key") or universe,
                "progress": data.get("progress"),
                "note": "scanning for names running into overhead supply…"}

    # Already ordered by `into_supply.sort_key` inside the scan.
    rows = list(data.get("supply_rows") or [])
    flash_syms = _flash_symbols()
    tiles = []
    for rank, r in enumerate(rows):
        sym = (r.get("symbol") or "").upper()
        sup = r.get("supply") or {}
        ceiling = sup.get("ceiling") or {}
        if not sym or not ceiling:
            continue

        last = _num(r.get("last_price"))
        c_lo, c_hi = _num(ceiling.get("lo")), _num(ceiling.get("hi"))
        floor = sup.get("support_below") or {}
        f_lo, f_hi = _num(floor.get("lo")), _num(floor.get("hi"))

        bands = []
        if c_lo is not None and c_hi is not None:
            bands.append({"kind": "supply", "lo": c_lo, "hi": c_hi,
                          "label": "ceiling"})
        if f_lo is not None and f_hi is not None:
            bands.append({"kind": "demand", "lo": f_lo, "hi": f_hi,
                          "label": "support", **LP.pad_fields(floor)})

        # `neutral` for the levels and `now` for price: none of these is a BUY,
        # a STOP or a TARGET, and borrowing those tones would dress a caution
        # flag up as a plan.
        lines = []
        if c_lo is not None:
            lines.append({"price": c_lo, "label": f"ceiling {c_lo:.2f}",
                          "tone": "target"})
        if last is not None:
            lines.append({"price": last, "label": "now", "tone": "now"})
        if f_hi is not None:
            lines.append({"price": f_hi, "label": f"support {f_hi:.2f}",
                          "tone": "neutral"})

        dist = _num(sup.get("distance_pct"))
        down = _num(sup.get("downside_pct"))
        ratio = _num(sup.get("room_ratio"))
        liq = r.get("liquidity") or {}
        stats = [
            {"k": "To ceiling", "v": ("at it" if dist is not None and dist <= 0.05
                                      else f"{dist:.1f}%" if dist is not None else "—")},
            {"k": "To support", "v": f"{down:.1f}%" if down is not None else "—"},
            {"k": "Room up:down", "v": f"{ratio:.2f}" if ratio is not None else "—"},
            {"k": "Ceiling tested", "v": (f"{ceiling.get('touches')}x"
                                          if ceiling.get("touches") else "—")},
            {"k": "Liquidity", "v": (liq.get("tier") or "—")},
        ]

        run = _num(sup.get("run_up_pct"))
        inside = sup.get("state") == "AT_CEILING"
        why = (
            (f"inside overhead supply ${c_lo:.2f}–${c_hi:.2f}" if inside
             else f"{dist:.1f}% under overhead supply ${c_lo:.2f}–${c_hi:.2f}")
            + (f", {ceiling.get('touches')}x tested" if ceiling.get("touches") else "")
            + (f" · rallied {run:.0f}% into it" if run is not None else "")
            + (f" · next support {down:.1f}% below" if down is not None else "")
        )

        badges = []
        # His own observation (2026-08-25): "some of supply ones are actually
        # bullish and accumulating" — now the tile says which. Money flowing
        # IN at a ceiling is pressure to break it; distribution at a ceiling
        # is the lid holding.
        fb = _flow_badge(r.get("inflow"))
        if fb:
            badges.append(fb)
        if inside:
            badges.append({"text": "At the lid", "tone": "warn"})
        if ratio is not None and ratio < 1.0:
            badges.append({"text": "More room down", "tone": "warn"})
        if sup.get("ceiling_bars_since_test") is not None and \
                sup["ceiling_bars_since_test"] <= 21:
            badges.append({"text": "Tested recently", "tone": "muted"})
        if sym in flash_syms:
            # A burst AT a supply ceiling: sell burst = the lid being defended,
            # buy burst = someone paying up into it. Either way he wants to see
            # it (Trade Flash, 2026-08-24) — the side lives in the flash strip.
            badges.append({"text": "⚡ Tape burst at zone", "tone": "warn"})

        tiles.append({
            "symbol": sym,
            "name": r.get("name") or _name_for(sym),
            # Supply, not Setup. The actionable read here IS the zone
            # inventory — there is no plan tab answer to send him to.
            "href": _href(sym, "supply"),
            "bars": [],
            "_bars": {"days": _zone_window(ceiling, days)},
            "bands": bands,
            "lines": lines,
            "markers": [],
            "stats": stats,
            "why": why,
            "theme": _theme(sym),
            "badges": badges,
            # `_finish` ranks by `_score` DESCENDING. Deriving it from the
            # POSITION in the already-sorted list reproduces
            # `into_supply.sort_key` exactly, without inventing weights to
            # squash a four-part ordering into one number — there stays exactly
            # one definition of "most urgent", and it lives in that function.
            "_score": float(len(rows) - rank),
            "_m": tile_metrics(r),
        })
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    gex_as_of = _gex_decor(out, "supply")
    _supply_live_decor(out)
    return {"tiles": out, **meta,
            "gex_as_of": gex_as_of,
            "matched": len(rows),
            "universe_key": data.get("universe_key"),
            "universe_label": data.get("universe_label"),
            # The universes the server actually offers, so the tab's
            # dropdown cannot drift from demand_reentry.UNIVERSES.
            "universe_choices": data.get("universe_choices"),
            "scanned": data.get("scanned"),
            "generated_at": data.get("as_of"),
            "note": (None if rows else
                     "Nothing is sitting under a tested ceiling right now."),
            "disclaimer": _supply_disclaimer()}


ABOVE_LID_TEXT = "↑ live print ABOVE the lid"


def _supply_live_decor(tiles: list) -> int:
    """Re-read 'At the lid' against the LIVE print (2026-09-14).

    The Into Supply tab keeps the scan-time state while `attach_live_now`
    moves the `now` line to the live trade, so a tile could show `now` above
    the red ceiling with an 'At the lid' chip under it (ALDX, SPT after the
    close). The zones and deep tabs re-state on the live print; this tab was
    left out. The chip is swapped, nothing is re-ranked or dropped.
    """
    if not tiles:
        return 0
    try:
        live = _live_last([t.get("symbol") for t in tiles if t.get("symbol")])
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: supply live decor failed: %s", exc)
        return 0
    n = 0
    for t in tiles:
        px = _num((live or {}).get(t.get("symbol")))
        ceiling = next((b for b in (t.get("bands") or [])
                        if (b or {}).get("kind") == "supply"), None)
        hi = _num((ceiling or {}).get("hi"))
        if px is None or hi is None or px <= hi:
            continue
        badges = [b for b in (t.get("badges") or []) if (b or {}).get("text") != "At the lid"]
        badges.insert(0, {"text": ABOVE_LID_TEXT, "tone": "warn"})
        t["badges"] = badges
        n += 1
    return n


def zero_dte_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                   symbols: Optional[list] = None, **_ignored) -> dict:
    """0DTE — same-day expiry calls and puts, under a gamma-regime banner.

    Ajay 2026-08-24: *"a new tab for ODTE type of options calls... put two
    categories... this will require a lot of accuracy and much better data like
    order book"*. He then chose calls/puts as the two categories inside a
    pinned/unpinned banner, with a suggested strike recorded to a ledger.

    Two structural departures from every other tab, both deliberate:

    * **It does not read the demand scan.** Every other board slices one cached
      equity pass. This one reads live option chains, because a 0DTE quote is
      stale in seconds and there is nothing in the daily cache that prices one.
    * **NO PLAN LINES, and no BUY tone anywhere.** The lines are strikes, walls
      and the pin — structure, not a trade. `supply_tiles` made the same call
      for the same reason: drawing an entry would invent one.

    The banner is per-symbol rather than global. Measured 2026-08-24, the same
    session had AMZN/GOOGL/META/MSFT pinned while SPY/QQQ/NVDA/TSLA amplified —
    one banner over the board would have been wrong for half of it.
    """
    from options import zero_dte as Z

    data = Z.board(symbols=symbols)
    rows = list(data.get("rows") or [])
    tiles = []
    for rank, r in enumerate(rows):
        sym = (r.get("symbol") or "").upper()
        spot = _num(r.get("spot"))
        if not sym or spot is None:
            continue
        reg = r.get("regime") or {}
        call, put = r.get("call"), r.get("put")

        # The wall-to-wall range as a band: where dealer hedging is expected to
        # contain the tape. `neutral` because it is a range, not a zone anyone
        # is buying or selling into.
        bands = []
        cw, pw = _num(reg.get("call_wall")), _num(reg.get("put_wall"))
        if cw is not None and pw is not None and pw < cw:
            bands.append({"kind": "neutral", "lo": pw, "hi": cw,
                          "label": "gamma walls"})

        lines = [{"price": spot, "label": "now", "tone": "now"}]
        if call and _num(call.get("strike")) is not None:
            k = _num(call.get("strike"))
            lines.append({"price": k, "label": f"call {k:g}", "tone": "target"})
        if put and _num(put.get("strike")) is not None:
            k = _num(put.get("strike"))
            lines.append({"price": k, "label": f"put {k:g}", "tone": "neutral"})
        mp = _num(r.get("max_pain"))
        # A tied pin is not a pin — opex flags when the runner-up lands within
        # 1% of the minimum, and drawing a magnet the OI grid does not support
        # would be the most confident-looking line on the chart.
        if mp is not None and not r.get("max_pain_tie"):
            lines.append({"price": mp, "label": f"pin {mp:g}", "tone": "neutral"})

        em = _num(r.get("expected_move_pct"))

        def _leg(c):
            """One side, in the two numbers that decide it."""
            if not c:
                return "—"
            mn = _num(c.get("moves_needed"))
            return (f"{c.get('strike'):g} · {mn:g}x" if mn is not None
                    else f"{c.get('strike'):g}")

        # Worst theta across the two suggested legs. The headline risk on a
        # 0DTE is not the spread, it is that theta routinely exceeds the whole
        # premium — measured at 787% on SPY's own suggestion, 2026-08-24.
        burns = [_num((c or {}).get("theta_burn_pct")) for c in (call, put)]
        burns = [b for b in burns if b is not None]
        worst_burn = max(burns) if burns else None
        spreads = [_num((c or {}).get("spread_pct")) for c in (call, put)]
        spreads = [x for x in spreads if x is not None]

        stats = [
            {"k": "Expected move", "v": f"±{em:.2f}%" if em is not None else "—"},
            {"k": "Call", "v": _leg(call)},
            {"k": "Put", "v": _leg(put)},
            {"k": "Theta/day", "v": (f"{worst_burn:.0f}% of premium"
                                     if worst_burn is not None else "—")},
            {"k": "Spread", "v": (f"{min(spreads):.0f}–{max(spreads):.0f}%"
                                  if len(spreads) > 1 else
                                  f"{spreads[0]:.0f}%" if spreads else "—")},
        ]

        pinned = reg.get("regime") == "PINNED"
        best = None
        for c in (call, put):
            v = _num((c or {}).get("moves_needed"))
            if v is not None and (best is None or v < best):
                best = v
        why = (
            (f"needs {best:g}x today's expected move to double"
             if best is not None else "nothing clears the spread and delta floors")
            + (f" · dealers {'PIN' if pinned else 'AMPLIFY'}"
               if reg.get("regime") != "UNKNOWN" else "")
            + (f" · expected ±{em:.2f}%" if em is not None else "")
            + (f" · theta {worst_burn:.0f}%/day" if worst_burn is not None else "")
        )

        badges = []
        if reg.get("regime") == "PINNED":
            # A pin is the WARNING here, not the good news. This board is for
            # someone buying premium, and suppression is the thing that kills it.
            badges.append({"text": "Pinned", "tone": "warn"})
        elif reg.get("regime") == "AMPLIFYING":
            badges.append({"text": "Amplifying", "tone": "good"})
        if reg.get("fragile"):
            badges.append({"text": "Gamma unsettled", "tone": "muted"})
        if worst_burn is not None and worst_burn >= 200:
            badges.append({"text": "Theta > 2x premium", "tone": "warn"})
        if not call and not put:
            badges.append({"text": "Nothing tradeable", "tone": "muted"})
        if r.get("gex_reliability") == "single_name":
            # opex's own caveat, carried rather than dropped: the blind sign
            # rule can invert on single-name momentum leaders.
            badges.append({"text": "Single-name gamma", "tone": "muted"})

        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            # The SEPA detail page's own options tab — a tab that EXISTS.
            # This first shipped as _href(sym, "zero_dte"), which is not in
            # SepaCandidate's TABS, so every tile silently fell back to the
            # chart tab. Every other board deep-links somewhere real (setup,
            # supply, breakout); this now does too, and `options` is the
            # topically right landing spot for an options tile.
            "href": _href(sym, "options"),
            "bands": bands,
            "lines": lines,
            "stats": stats,
            "why": why,
            "badges": badges,
            "zero_dte": r,
            # Position, not a weighted score — one definition of "least work
            # required", the same discipline `supply_tiles` uses.
            "_score": float(len(rows) - rank),
        })

    # `min_tier="any"` explicitly. The floor reads `_m.avg_turnover`, which
    # these tiles do not carry — every row would fail it on MISSING data rather
    # than on being thin. It would also be meaningless here: a name only has a
    # daily expiry because it is already among the most liquid on the tape.
    out, meta = _finish(tiles, limit, False, days, sort=DEFAULT_SORT,
                        min_tier="any")
    return {"tiles": out, **meta,
            "matched": len(rows),
            "expiry": data.get("expiry"),
            "session": data.get("session"),
            "with_chain": data.get("with_chain"),
            "with_contract": data.get("with_contract"),
            "cached_age_sec": data.get("cached_age_sec"),
            "generated_at": data.get("as_of"),
            "note": (None if rows else
                     "No same-day expiries found for any name on the list."),
            "disclaimer": data.get("disclaimer")}


def _supply_disclaimer() -> str:
    from supply_demand import into_supply as I
    return I.DISCLAIMER


def zone_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
               universe: str = "full", themes_first: bool = THEMES_FIRST_DEFAULT,
               sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER,
               phase: str = "reached", target: str = "zone",
               min_room: Optional[float] = None) -> dict:
    # One board, two moments (Ajay 2026-08-31: "find a way to show me both
    # and give me toggle reaching vs already reached"). `reached` is the
    # historical board — price back INSIDE a tested band. `approaching` is the
    # same scan's fourth predicate — price still ABOVE the band, close, and
    # FALLING toward it — so the order can be set BEFORE the arrival instead
    # of read about afterward. Same cache, zero extra scan cost.
    from supply_demand import demand_reentry as D

    data = D.cached_or_warm(universe, limit=LIMIT_MAX)
    if data.get("warming"):
        # Deliberately non-blocking: the board warms in a background thread and
        # the page polls. Never wait here (see the 2026-08-14 524).
        # Same live counter the Back in Demand tab shows. Both tabs read the
        # SAME demand_reentry cache, so they are watching one scan — showing it
        # in one place and a static sentence in the other is what made Ajay ask
        # whether the two pages were even being updated together (2026-08-17).
        return {"tiles": [], "warming": True,
                "universe_key": data.get("universe_key") or universe,
                "progress": data.get("progress"),
                # Pinned: the strip is there WHILE the board is still scanning.
                "index_zones": _index_strip(),
                "note": "scanning for demand-zone pullbacks…"}

    # A 2x2 since 2026-08-31 ("hit the 'In the orderblock' to see all the
    # stocks"): the PHASE gives the moment (approaching | reached), the TARGET
    # gives the level (demand band | fresh SMC order block).
    if phase == "approaching":
        rows = (data.get("approaching_ob_rows")
                if target == "order_block"
                else data.get("approaching_rows")) or []
    elif target == "order_block":
        # Reached, order-block flavour: INSIDE a fresh block on its first
        # touch. Youngest block first — the scan pre-sorts.
        rows = data.get("in_ob_rows") or []
    else:
        rows = [r for r in (data.get("rows") or []) if r.get("is_reentry")]
    matched = len(rows)
    # Fetched ONCE and reused — by the bounce gate, the room floor, the
    # read-time re-rank AND the pinned index strip, which is why the strip's
    # symbols ride along here instead of costing a second provider call.
    live_rows = _live_rows([r.get("symbol") for r in rows] + _index_symbols())
    live = _live_last([r.get("symbol") for r in rows], live_rows)
    rows, dropped_bounced = drop_bounced(
        rows, lambda r: _bounce_ref_hi(r, phase, target), live)
    # The room floor (Ajay 2026-09-05, TRU: "There is only 0.5% room"): hide
    # names without `min_room` % of room from the LIVE print to the first
    # unbroken band overhead. Same print the bounce gate just used.
    rows, hidden_low_room, rooms = drop_low_room(rows, live, min_room)
    # Read-time order (2026-09-03). Approaching (both targets) and In-the-block
    # re-rank on the LIVE print with the scan's own key — closest first, flow
    # inside a 0.5% bucket; in_ob keeps block age as the lead. The REACHED zone
    # board is untouched: its rows are all inside the band, and it keeps the
    # measured R:R order plus the cheetah composite below.
    rank_key = (None if phase != "approaching" and target != "order_block"
                else _order.in_ob_key if phase != "approaching"
                else _order.approaching_ob_key if target == "order_block"
                else _order.approaching_key)
    if rank_key is not None:
        rows = rerank_live(rows, rank_key, live)
    flash_syms = _flash_symbols()
    tiles = []
    for rank, r in enumerate(rows):
        sym = (r.get("symbol") or "").upper()
        if not sym:
            continue
        plan = r.get("plan") or {}
        zone = r.get("entry_zone") or {}

        _ob = (None if target != "order_block"
               else r.get("approaching_ob") if phase == "approaching"
               else r.get("in_ob"))

        bands = []
        z_lo, z_hi = _num(zone.get("lo")), _num(zone.get("hi"))
        if z_lo is not None and z_hi is not None:
            bands.append({"kind": "demand", "lo": z_lo, "hi": z_hi, "label": "demand",
                          **LP.pad_fields(zone)})
        if _ob:
            blk = _ob.get("block") or {}
            b_lo, b_hi = _num(blk.get("lo")), _num(blk.get("hi"))
            if b_lo is not None and b_hi is not None:
                # The level this flavour is ABOUT — drawn in the SMC purple the
                # other surfaces already use, never in the band green: an order
                # block is a footprint, not the same kind of evidence.
                bands.append({"kind": "order_block", "lo": b_lo, "hi": b_hi,
                              "label": "order block"})
        # THE TWO LIDS PRICE MEETS FIRST, not the two highest (2026-09-14).
        # `supply_zones` is the four NEAREST bands sorted high→low, so `[:2]`
        # was the two highest of those four: the first lid overhead — the one
        # the TARGET line points at — was usually not drawn while lids 30–50%
        # away were, and when fewer than two of the four sat above price a
        # BROKEN lid under the print painted red under the green demand band
        # (measured on the live board: 36/116 reached rows missing their
        # first overhead, HL/CSX with a supply box drawn below the price).
        for s in _lids_above(r.get("supply_zones") or [], _live_px(r, live)):
            bands.append({"kind": "supply", "lo": s["lo"], "hi": s["hi"], "label": "supply"})

        lines = []
        if _ob and (_ob.get("trade") or {}).get("entry") is not None:
            # The order-block trade, not the zone plan — drawing the zone's BUY
            # on an order-block tile would price the wrong level.
            t = _ob["trade"]
            lines.append({"price": t["entry"], "label": "BUY", "tone": "buy"})
            if t.get("stop") is not None:
                lines.append({"price": t["stop"], "label": "STOP", "tone": "stop"})
            if t.get("target1") is not None:
                lines.append({"price": t["target1"], "label": "TARGET",
                              "tone": "target"})
        else:
            for key, label, tone in (("entry_ref", "BUY", "buy"),
                                     ("stop", "STOP", "stop"),
                                     ("target", "TARGET", "target")):
                p = _num(plan.get(key))
                if p is not None:
                    lines.append({"price": p, "label": label, "tone": tone})

        rr = _num(plan.get("rr"))
        be = _num(r.get("breakeven_win_pct"))
        liq = r.get("liquidity") or {}
        stats = [{"k": "R:R", "v": f"{rr:.1f}R" if rr is not None else "—"},
                 {"k": "Break-even", "v": f"{be:.0f}%" if be is not None else "—"},
                 {"k": "Liquidity", "v": (liq.get("tier") or "—")},
                 {"k": "Back in", "v": (f"{r.get('bars_since_above')}d"
                                        if r.get("bars_since_above") is not None else "—")},
                 # Room to the first unbroken band overhead on the live print
                 # ("+12.4% -> 84.10" | "open sky" | "in band"), 2026-09-05.
                 _room_stat_row(rooms, sym)]

        fell = _num(r.get("fell_from_pct"))
        appr_ob = (r.get("approaching_ob")
                   if phase == "approaching" and target == "order_block" else None)
        in_ob = (r.get("in_ob")
                 if phase != "approaching" and target == "order_block" else None)
        appr = (r.get("approaching")
                if phase == "approaching" and target != "order_block" else None)
        if in_ob:
            blk = in_ob.get("block") or {}
            why = (f"inside a fresh order block on its first touch — "
                   f"{in_ob.get('depth_pct')}% deep into the last down candle "
                   f"before a {blk.get('displacement_atr')}×ATR impulse "
                   f"{blk.get('bars_ago')} bars ago")
        elif appr_ob:
            blk = appr_ob.get("block") or {}
            why = (f"falling toward a fresh order block — "
                   f"{_dist_text(_disp_dist(r, live, appr_ob, 'block'), 'it', 'the block')}, "
                   f"down {abs(appr_ob['drift_pct']):.1f}% in "
                   f"{appr_ob['drift_bars']} sessions; the block is the last down "
                   f"candle before a {blk.get('displacement_atr')}×ATR impulse "
                   f"{blk.get('bars_ago')} bars ago")
        elif appr:
            why = (f"falling toward a tested band — "
                   f"{_dist_text(_disp_dist(r, live, appr, 'band'), 'it', 'the band')}, "
                   f"down {abs(appr['drift_pct']):.1f}% in {appr['drift_bars']} sessions")
        else:
            why = ((r.get("verdict") or {}).get("entry_read")
                   or (f"pulled back {fell:.0f}% into a demand zone it had left"
                       if fell is not None else "back inside a demand zone"))
        # Which way it got here TODAY (2026-09-08): falling into / bouncing off.
        ap_badge = (_approach_badge(sym, bands[0], live_rows, live)
                    if bands and bands[0].get("kind") == "demand" else None)
        if ap_badge:
            why = f"{why} — {ap_badge['_text']}"

        tiles.append({
            "symbol": sym,
            "name": r.get("name") or _name_for(sym),
            # Supply / Demand tab (Ajay 2026-09-03 "all pages"); this replaced
            # the 2026-08-17 Setup default — the Supply tab draws the same bands
            # at 6 months and carries today's live bar, so the arrival he just
            # saw on the tile is the first thing on the page.
            "href": _href(sym, "supply"),
            "bars": [],
            # Per-TILE window, not the board default. Zones are computed over
            # 252 bars while the board charted 130, so a band could be drawn
            # with every touch that defines it off-screen — measured
            # 2026-08-16, and Ajay studies these charts to learn the pattern.
            # Reach back far enough to show the oldest defining swing, clamped
            # so a legible chart is never traded away: 130 is the floor (the
            # non-Retina legibility limit) and 252 the ceiling (the Retina one,
            # measured at 255). Median lands ~156 rather than a flat 252, which
            # is why this costs ~52KB instead of ~248KB on a 24-tile board.
            "_bars": {"days": _zone_window(zone, days)},
            "bands": bands,
            "lines": lines,
            "markers": [],
            "stats": stats,
            "why": why,
            "theme": _theme(sym),
            # Falling-knife flag for _knife_decor (2026-09-09). demand_reentry
            # already computes it per row; passing it through beats reloading
            # prices once per tile.
            "_knife": bool(r.get("is_knife")),
            "_sweep": ((r.get("sweep") or {}).get("state")),
            "_flow": _order.inflow_of(r),
            "badges": (([{"text": ap_badge["text"], "tone": ap_badge["tone"]}] if ap_badge else [])
                + ([
                # The approach board's own facts lead: how far, how fast.
                _dist_badge(_disp_dist(r, live, appr, 'band'), "the band"),
                {"text": f"\u2193 {abs(appr['drift_pct']):.1f}% / {appr['drift_bars']}d",
                 "tone": "muted"}] if appr else [])
                + ([
                _dist_badge(_disp_dist(r, live, appr_ob, 'block'), "the order block"),
                {"text": f"\u2193 {abs(appr_ob['drift_pct']):.1f}% / {appr_ob['drift_bars']}d",
                 "tone": "muted"},
                {"text": "SMC \u00b7 uncited", "tone": "muted"}] if appr_ob else [])
                + ([
                {"text": "\u25c9 in the order block", "tone": "good"},
                {"text": f"{(in_ob.get('block') or {}).get('bars_ago')} bars old",
                 "tone": "muted"},
                {"text": "SMC \u00b7 uncited", "tone": "muted"}] if in_ob else [])
                + _zone_badges(r))
                + ([fb] if (fb := _flow_badge(_order.inflow_of(r))) else [])
                + (
                # ⚡ Trade Flash (Ajay 2026-08-24): a >= $250k one-sided burst
                # printed in/near this name's zone TODAY — the tape trigger his
                # zone entries were missing. Badge only; the detail lives in
                # the Tape tab and the Supply & Demand flash strip.
                [{"text": "⚡ Tape burst at zone", "tone": "good"}]
                if sym in flash_syms else []),
            # Approaching / In-the-block: the score IS the position in the
            # live re-rank above (`_finish` ranks `_score` DESCENDING) — one
            # definition of the order, not a second weighted one (the
            # supply_tiles pattern). The reached board keeps the quality of
            # the plan (R:R), composited with flow x velocity below.
            "_score": (float(len(rows) - rank) if rank_key is not None
                       else (rr or 0.0)),
            "_m": tile_metrics(r),
        })
    # Cheetahs first (Ajay 2026-08-25: "fix the ranking of these Cheetahs on
    # top"). Default order = money flow, then how fast the share supply turns,
    # then his R:R within each bucket. Velocity needs the reference lookup, so
    # the whole matched set (<= LIMIT_MAX rows, process-cached) is enriched
    # BEFORE ranking — an explicit dropdown sort still overrides all of this.
    attach_velocity(tiles)
    if phase != "approaching" and target != "order_block":
        # Cheetah composite (flow × velocity × R:R) ranks the REACHED board.
        # The approaching board must NOT take it: its whole question is "which
        # band gets hit first", and a strong-flow name 4.8% out ranking above
        # a neutral one 0.3% out would answer a different question than the
        # toggle promises.
        for t in tiles:
            f = {"inflow": 2.0, None: 1.0, "neutral": 1.0,
                 "distribution": 0.0}.get(((t.get("_flow") or {}).get("state")), 1.0)
            v = (t.get("_m") or {}).get("velocity")
            vlead = (2.0 if v is not None and v >= VELOCITY_FAST_PCT else
                     0.0 if v is not None and v <= VELOCITY_SLOW_PCT else 1.0)
            t["_score"] = f * 10000.0 + vlead * 1000.0 + (t.get("_score") or 0.0)
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    gex_as_of = _gex_decor(out, "demand")
    _dwell_decor(out)
    _knife_decor(out)
    _sweep_decor(out)
    attach_heat(out)
    _heat_decor(out)
    return {"tiles": out, **meta,
            "gex_as_of": gex_as_of,
            # Pinned, never filtered / ordered / gated by the controls above.
            "index_zones": _index_strip(live, live_rows),
            "phase": ("approaching" if phase == "approaching" else "reached"),
            "target": ("order_block" if target == "order_block" else "zone"),
            "matched": matched,
            "dropped_bounced": dropped_bounced,
            "bounce_done_pct": BOUNCE_DONE_PCT,
            **_room_meta(min_room, hidden_low_room),
            "universe_key": data.get("universe_key"),
            "universe_label": data.get("universe_label"),
            # The universes the server actually offers, so the tab's
            # dropdown cannot drift from demand_reentry.UNIVERSES.
            "universe_choices": data.get("universe_choices"),
            "scanned": data.get("scanned"),
            # demand_reentry stamps its payload "as_of", not "generated_at" —
            # reading the wrong key here sent generated_at:null on every zones
            # response, which is why the board could never say when it scanned
            # (Ajay 2026-08-25: "I am lil skeptical this is working becuz I
            # have been seeing these from 2 days").
            "generated_at": data.get("as_of")}


# ---------------------------------------------------------------------------
# tab — Quick Bounce (Ajay 2026-09-06): names that historically turned at a
# demand band THE SAME DAY (or gapped up next morning), sitting at / just
# above a proven demand band now, with room to the first proven lid.
# supply_demand/quick_bounce.py owns the study + the row rule; this only
# draws. Stats are rebuilt weekly (cron) into Mongo `quick_bounce_stats`.
# ---------------------------------------------------------------------------
def _qb_study(meta: Optional[dict]) -> Optional[dict]:
    if not isinstance(meta, dict):
        return None
    keys = ("as_of", "universe", "studied", "events", "quick", "same_day", "gap_up",
            "quick_rate_pct", "first_day_rate_pct", "placebo_rate_pct", "edge_pts",
            "qualifying", "persistence", "params")
    return {k: meta.get(k) for k in keys}


def quick_bounce_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                       themes_first: bool = THEMES_FIRST_DEFAULT,
                       sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER,
                       min_room: Optional[float] = None) -> dict:
    from supply_demand import quick_bounce as QB, zone_store
    from supply_demand import room_floor as RF

    stats = QB.load_stats()
    meta = QB.load_meta()
    study = _qb_study(meta)
    base = {"tiles": [], "study": study, "disclaimer": QB.DISCLAIMER,
            **_room_meta(min_room, 0)}
    if not stats:
        return {**base, "note": "Quick-bounce statistics are not built yet — the weekly study "
                                "(python -m supply_demand.quick_bounce) fills them."}
    qual = {s: st for s, st in stats.items() if QB.qualifies(st)}
    if not qual:
        return {**base, "note": "No name in the universe clears the list bar "
                                "(>= %d visits, >= %d%% quick)." % (QB.MIN_EVENTS, QB.MIN_QUICK_RATE_PCT)}
    store_day, docs = zone_store.load_latest(list(qual))
    live = _live_last(list(qual))
    prints = {s: px for s, px in live.items() if px}
    for s, d in docs.items():
        if s not in prints:                      # no live print: the store's last closed bar
            px = _num(d.get("prev_close"))       # (store docs carry prev_close, not `recent`)
            if px:
                prints[s] = px
    floor = RF.MIN_ROOM_DEFAULT if min_room is None else float(min_room)
    res = QB.live_rows(qual, docs, prints, floor if floor > 0 else None)
    rows = res["rows"]
    tiles = []
    for rank, r in enumerate(rows):
        sym = r["symbol"]
        band = r["band"]
        st = r["stats"] or {}
        room = r.get("room") or {}
        bands = [{"kind": "demand", "lo": band["lo"], "hi": band["hi"], "label": "demand",
                  **LP.pad_fields(band)}]
        tb = room.get("band") or {}
        if _num(tb.get("lo")) is not None and _num(tb.get("hi")) is not None:
            bands.append({"kind": "supply", "lo": float(tb["lo"]), "hi": float(tb["hi"]),
                          "label": "first proven lid"})
        lines = [{"price": float(band["hi"]), "label": "BUY", "tone": "buy"},
                 {"price": float(r["stop"]), "label": "STOP", "tone": "stop"}]
        if r.get("target") is not None:
            lines.append({"price": float(r["target"]), "label": "TARGET", "tone": "target"})
        n, q = int(st.get("events") or 0), int(st.get("quick") or 0)
        rate = st.get("quick_rate_pct")
        first = int(st.get("first_day_quick") or 0)
        stats_rows = [
            {"k": "Quick", "v": f"{q}/{n} ({rate:.0f}%)" if rate is not None else "—"},
            {"k": "1st day", "v": f"{first}/{n}"},
            {"k": "Any-day base", "v": (f"{st['placebo_rate_pct']:.0f}%"
                                        if st.get("placebo_rate_pct") is not None else "—")},
            {"k": "To band", "v": ("inside" if r["state"] == "inside" else f"+{r['dist_pct']:.1f}%")},
            {"k": "Room", "v": (f"+{room['room_pct']:g}% → {room['target']:g}" if room.get("target")
                                else "open sky")},
            {"k": "Risk", "v": f"{r['risk_pct']:.1f}% → {r['stop']:g}"},
            {"k": "Last quick", "v": st.get("last_quick_date") or "—"},
        ]
        edge = st.get("edge_pts")
        badges = [({"text": "◉ in the demand band", "tone": "good"} if r["state"] == "inside"
                   else {"text": f"{r['dist_pct']:.1f}% above the band", "tone": "muted"}),
                  {"text": f"🪃 same-day {int(st.get('same_day') or 0)} · gap-up {int(st.get('gap_up') or 0)}",
                   "tone": "good" if q else "muted"}]
        # A reclaim from BELOW (2026-09-14): the name closed under this
        # floor inside the last five sessions and popped back. The zones
        # board refuses that band as broken; his 2026-09-08 autopsy measured
        # reclaims at 66% stop-hit. Said on the tile, not hidden — the list
        # is unchanged, the reader is warned.
        under = int(r.get("closed_under_recent") or 0)
        if under:
            badges.insert(1, {"text": f"🔪 closed under the floor {under}× in 5d",
                              "tone": "warn"})
        if edge is not None:
            badges.append({"text": f"{edge:+.0f} pts vs its own base rate",
                           "tone": "good" if edge >= 10 else "muted"})
        if r.get("rr") is not None:
            badges.append({"text": f"{r['rr']:.1f}R to the lid", "tone": "good" if r["rr"] >= 2 else "muted"})
        tiles.append({
            "symbol": sym, "name": _name_for(sym),
            "title": f"{sym} — quick bounce {rate:.0f}% ({q}/{n})" if rate is not None else sym,
            "why": r.get("plan") or "",
            "href": _href(sym, "supply"),
            "bars": [],
            # The band was read over 252 bars; 130 left 16/43 tiles with every
            # defining swing off-screen (2026-09-14). Size to the store's copy.
            "_bars": {"days": _zone_window(_stored_band(docs.get(sym), band), days)},
            "bands": bands, "lines": lines, "markers": [],
            "stats": stats_rows, "badges": badges, "theme": _theme(sym),
            "_score": float(len(rows) - rank),
            "_m": {"avg_turnover": _num(stats.get(sym, {}).get("avg_dollar_vol_50")),
                   "velocity": None, "avg_shares": None},
        })
    out, fmeta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    return {"tiles": out, **fmeta, "study": study, "disclaimer": QB.DISCLAIMER,
            "matched": len(rows), "qualifying": len(qual),
            "no_band": res["no_band"], "no_print": res["no_print"],
            "store_date": store_day.isoformat() if store_day else None,
            "generated_at": (meta or {}).get("generated_at"),
            **_room_meta(min_room, res["hidden_room"])}


def _hhmm_et(iso) -> Optional[str]:
    """'15:59' from a zone-edge stamp — already ET with its offset
    ("2026-09-04T15:59:03-04:00"), so a substring, never a conversion."""
    s = str(iso or "")
    return s[11:16] if len(s) >= 16 and s[10] == "T" else None


def last_label(session) -> str:
    """The Breaking tile's price line: 'LAST' in regular hours, tagged when the
    pass read an extended-hours print (2026-09-08) so a pre-market mark is
    never mistaken for a session print."""
    return {"premarket": "LAST · PRE", "afterhours": "LAST · AH"}.get(str(session or ""), "LAST")


def breaking_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                   themes_first: bool = THEMES_FIRST_DEFAULT,
                   sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER,
                   min_room: Optional[float] = None) -> dict:
    """🚀 Breaking resistance as chart cards.

    Ajay 2026-09-06: "Can you change the deep demand to be like In Demand
    with charts and cards?" — the Deep Demand tab opened with the zone-edge
    breaking list as ~200 TEXT rows above its own seven cards. That list is
    now this board: every row of the last zone-edge pass (supply_demand.
    zone_edge, the minute cron behind the 🚀 pushes) drawn as the same tile
    the demand boards use, in the pass's own order — broke today first, then
    new highs, then nearest to the ceiling. Deep Demand is cards only.

    Prints and distances are the PASS's (its stamp goes on the page as
    pass_as_of / in_session / reason); the tile's bars are the closed daily
    frame. Room is room_floor.room_block from that print to the next PROVEN
    band beyond the ceiling being tested (the ceiling itself excluded as the
    entry band), so the 5% floor the phone uses hides names with a lid
    straight overhead — open sky passes. Turnover for the liquidity tiers is
    the quick-bounce study's avg_dollar_vol_50 (the only per-name turnover
    cache covering this universe); a name outside it fails a real floor,
    the same rule as every board. Structure read, not advice.
    """
    from datetime import datetime as _dt
    from supply_demand import zone_edge as ZE, zone_store, quick_bounce as QB
    from supply_demand import room_floor as RF
    from supply_demand import lid_break as LB

    payload = ZE.api_payload()
    rows = [r for r in (payload.get("breaking") or [])
            if isinstance(r, dict) and r.get("symbol")]
    stamp = payload.get("as_of")
    gen = None
    if stamp:
        try:
            gen = _dt.fromisoformat(str(stamp)).timestamp()
        except ValueError:
            gen = None
    base = {"tiles": [], "pass_as_of": stamp, "pass_date": payload.get("date"),
            "in_session": bool(payload.get("in_session")), "reason": payload.get("reason"),
            "tape_session": payload.get("session"),
            "params": payload.get("params"), "edge_counts": payload.get("counts"),
            "generated_at": gen, "disclaimer": ZE.DISCLAIMER, **_room_meta(min_room, 0),
            # Ajay 2026-09-07: "when the last resistance break will the price go to
            # ATH" — the weekly lid-break study, pooled, printed under the pass line.
            "lid_break": LB.board_meta()}
    if not stamp:
        return {**base, "note": "No zone-edge pass stored yet — the board fills from the "
                                "first pass after 04:00 ET."}
    if not rows:
        hh = _hhmm_et(stamp)
        return {**base, "note": "nothing within %g%% of breaking its last supply band at the "
                                "last pass%s" % (ZE.EDGE_PCT, f" ({hh} ET)" if hh else "")}
    syms = [r["symbol"] for r in rows]
    store_day, docs = zone_store.load_latest(syms)
    turnover = QB.load_stats(syms) or {}
    lid_stats = LB.load_stats(syms) or {}
    floor = RF.MIN_ROOM_DEFAULT if min_room is None else float(min_room)
    hidden = 0
    tiles = []
    for rank, r in enumerate(rows):
        sym = r["symbol"]
        px = _num(r.get("last"))
        band = r.get("band") or {}
        lo, hi = _num(band.get("lo")), _num(band.get("hi"))
        if px is None or lo is None or hi is None or hi <= 0:
            continue
        doc = docs.get(sym) or {}
        room = RF.room_block(px, doc.get("bands") or [], band,
                             _num(doc.get("prev_close")), "live")
        if floor > 0 and not RF.meets_room_floor(room, floor):
            hidden += 1
            continue
        dist = float(_num(r.get("dist_pct")) or 0.0)
        broke = str(r.get("tier") or "") == "broke" or dist < 0
        touches = int(_num(band.get("touches")) or 0)
        strength = _num(band.get("strength"))
        overhead = int(_num(r.get("overhead_bands")) or 0)
        new_highs = bool(r.get("new_highs"))
        h252, p52 = _num(r.get("high_252")), _num(r.get("pct_to_52w"))
        since = r.get("first_seen")
        bands = [{"kind": "supply", "lo": float(lo), "hi": float(hi),
                  "label": "last supply · broke" if broke else "last supply · testing"}]
        if isinstance(room, dict) and room.get("target_lo") is not None:
            bands.append({"kind": "supply", "lo": float(room["target_lo"]),
                          "hi": float(room["target_hi"]), "label": "next proven lid"})
        lines = [{"price": float(hi), "label": "BREAK", "tone": "target"},
                 {"price": float(px), "label": last_label(payload.get("session")), "tone": "now"}]
        if h252 is not None and h252 > hi * 1.001:
            lines.append({"price": float(h252), "label": "52W", "tone": "neutral"})
        dist_txt = f"broke +{abs(dist):.1f}% today" if broke else f"{dist:.1f}% under the ceiling"
        over_txt = ("new highs" if new_highs
                    else (f"{overhead} supply above" if overhead else "clear above"))
        stats_rows = [
            {"k": "Ceiling", "v": f"{lo:g}–{hi:g}"},
            {"k": "To break", "v": f"+{abs(dist):.1f}% through" if broke else f"{dist:.1f}% under"},
            {"k": "Tested", "v": f"{touches}×" + (f" · str {strength:.0f}" if strength is not None else "")},
            {"k": "52w high", "v": (f"{h252:g} ({p52:+.1f}%)"
                                    if h252 is not None and p52 is not None else "—")},
            {"k": "Room", "v": RF.room_stat(room)},
            {"k": "Since", "v": str(since) if since else "—"},
        ]
        lid_txt = LB.card_stat(lid_stats.get(sym))
        if lid_txt:
            stats_rows.append({"k": "Lid breaks", "v": lid_txt})
        badges = [{"text": f"🚀 {dist_txt}", "tone": "good" if broke else "muted"},
                  {"text": ("◎ " if new_highs else "") + over_txt,
                   "tone": "good" if new_highs else ("warn" if overhead else "muted")},
                  {"text": f"tested {touches}×",
                   "tone": "good" if touches >= ZE.MIN_TOUCHES_PUSH else "muted"}]
        cap = _num(r.get("cap"))
        if cap:
            badges.append({"text": f"{_usd_short(cap)} cap", "tone": "muted"})
        why = (f"${px:g} · {dist_txt} its last supply band ${lo:g}–{hi:g} · {over_txt}"
               + (f" · 52w ${h252:g} ({p52:+.1f}%)" if h252 is not None and p52 is not None else "")
               + (f" · since {since}" if since else ""))
        tiles.append({
            "symbol": sym, "name": r.get("name") or _name_for(sym),
            "title": f"{sym} — 🚀 {'broke' if broke else 'breaking'} ${lo:g}–{hi:g}",
            "why": why, "href": _href(sym, "supply"),
            "bars": [],
            # Same window rule as the demand tabs (2026-09-14): 11/23 lids
            # were drawn with their oldest touch beyond a 130-bar tile.
            "_bars": {"days": _zone_window(_stored_band(doc, band), days)},
            "bands": bands, "lines": lines, "markers": [],
            "stats": stats_rows, "badges": badges, "theme": _theme(sym),
            "_score": float(len(rows) - rank),
            "_m": {"avg_turnover": _num((turnover.get(sym) or {}).get("avg_dollar_vol_50")),
                   "velocity": None, "avg_shares": None},
        })
    out, fmeta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    return {**base, "tiles": out, **fmeta, "matched": len(rows),
            "store_date": store_day.isoformat() if store_day else None,
            **_room_meta(min_room, hidden)}


def _zone_badges(r: dict) -> list[dict]:
    out = []
    v = (r.get("verdict") or {}).get("state")
    if v:
        out.append({"text": str(v).title(),
                    "tone": {"enter": "good", "watch": "warn"}.get(str(v).lower(), "muted")})
    sweep = (r.get("sweep") or {}).get("state")
    if sweep == "swept":
        out.append({"text": "Liquidity swept", "tone": "good"})
    rating = (r.get("venues") or {}).get("rating")
    if rating:
        out.append({"text": f"Dark {rating}", "tone": "muted"})
    return out


# ---------------------------------------------------------------------------
# tab 3 — previously winning patterns
# ---------------------------------------------------------------------------
def _pattern_label(p: str) -> str:
    return (p or "").replace("_", " ").title()


def zone_winner_tiles(limit: int = LIMIT_DEFAULT, days: int = 90) -> dict:
    """Demand-zone re-entries that reached target before stop.

    Ajay 2026-08-16: "In the past winners tab I wanna see the deman zones that
    were successful as well please."

    Source is the walk-forward backtest ledger written by
    `supply_demand.zone_backtest` (kind='zone', backtested=True), NOT live
    observations — there were none, the outcome was never recorded before now.
    Every row is a no-lookahead score: the decision saw bars only up to its own
    day, entry is the NEXT session's open, and a bar containing both stop and
    target counts as a loss.

    HONESTY: the same-bar wins are excluded here. 135 of 694 backtested trades
    hit their target on the entry bar itself because the first supply band sat
    a fraction above entry — those charts teach nothing about a re-entry, they
    just show a target that was never far away.
    """
    from patterns import history

    coll = history._coll()
    if coll is None:
        return {"tiles": [], "note": "zone ledger unavailable"}

    try:
        rows = list(coll.find({"kind": "zone",
                               "outcome": {"$in": [WIN_OUTCOME, LOSS_OUTCOME]}},
                              {"_id": 0}))
    except Exception as exc:
        log.warning("chart-maps: zone winners query failed: %s", exc)
        return {"tiles": [], "note": "zone ledger unavailable"}

    usable = [o for o in rows if (o.get("bars_to_outcome") or 0) > 0]
    wins = [o for o in usable if o.get("outcome") == WIN_OUTCOME]
    losses = [o for o in usable if o.get("outcome") == LOSS_OUTCOME]
    wins.sort(key=lambda o: str(o.get("et_date") or ""), reverse=True)

    tiles = []
    for i, o in enumerate(wins):
        sym = (o.get("symbol") or "").upper()
        confirm = str(o.get("confirmed_date") or o.get("et_date") or "")[:10]
        if not sym or not confirm:
            continue
        lo, hi = _num(o.get("zone_lo")), _num(o.get("zone_hi"))
        entry, tgt, stp = (_num(o.get("entry_open")), _num(o.get("target")),
                           _num(o.get("stop")))

        bands = []
        if lo is not None and hi is not None and hi > lo:
            bands.append({"kind": "demand", "lo": lo, "hi": hi, "label": "demand",
                          **LP.pad_fields({"kind": "demand", "lo": lo, "hi": hi})})
        lines = []
        for v, label, t in ((entry, "BUY", "buy"), (stp, "STOP", "stop"),
                            (tgt, "TARGET", "target")):
            if v is not None:
                lines.append({"price": v, "label": label, "tone": t})

        bto = o.get("bars_to_outcome")
        net = _num(o.get("net_pct"))
        rr = _num(o.get("rr"))
        stats = [{"k": "Entered", "v": confirm},
                 {"k": "Bars to target", "v": str(bto) if bto is not None else "—"},
                 {"k": "Net", "v": f"+{net:.1f}%" if net is not None else "—"},
                 {"k": "Planned R:R", "v": f"{rr:.1f}" if rr is not None else "—"}]
        fell = _num(o.get("fell_from_pct"))
        if fell is not None:
            stats.append({"k": "Fell from", "v": f"{fell:.0f}%"})

        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "supply"),
            "bars": [],
            "_bars": {"around": confirm,
                      "pad_after": int(bto or 21) + 12},
            "bands": bands,
            "lines": lines,
            "markers": [{"date": confirm, "label": "entry", "kind": "confirm"}],
            "stats": stats,
            "why": (f"came back into demand, hit target in {bto} bars"
                    if bto is not None else "came back into demand, hit target"),
            "theme": _theme(sym),
            "badges": [{"text": "Target hit", "tone": "good"},
                       {"text": "Backtested", "tone": "muted"}],
            "_score": float(len(wins) - i),
        })

    n = len(usable)
    return {
        "tiles": _finish(tiles, limit, themes_first=False, days=days,
                         min_tier="any")[0],
        "record": {
            "overall": {"wins": len(wins), "losses": len(losses), "n": n,
                        "win_pct": round(100.0 * len(wins) / n, 1) if n else None},
            "caveat": ("Walk-forward backtest, not live observations. Universe is "
                       "TODAY's liquid names, so delisted tickers are absent and "
                       "this number is biased UPWARD. Same-bar wins are excluded "
                       "from the charts. Read expectancy, not win rate — the live "
                       "board applies no minimum R:R, so trivially close targets "
                       "raise the win rate while paying nothing."),
        },
    }


def winner_tiles(limit: int = LIMIT_DEFAULT, days: int = 90,
                 pattern: Optional[str] = None,
                 minervini_only: bool = False) -> dict:
    """Past setups that reached their measure-rule target before their stop.

    HONESTY RULES BAKED IN HERE
    ---------------------------
    * The record reports wins AND the stop-first losses from the same raced
      denominator. A winners-only wall is a highlight reel.
    * Observations already at or past target when recorded are EXCLUDED: the
      move had happened before the ledger saw it, so the chart teaches nothing
      about the entry. Measured 2026-08-15: 8 of 117 raced observations.
    * Patterns are never ranked against each other by raw win-%. Their stop
      brackets differ roughly 2x (a double bottom's stop sits far below entry,
      a cup's handle stop is tight), which is exactly the comparison the
      2026-07-10 audit found broken.
    """
    from patterns import history

    coll = history._coll()
    if coll is None:
        return {"tiles": [], "note": "pattern ledger unavailable"}

    q = {"kind": "pattern", "status": "confirmed",
         "outcome": {"$in": [WIN_OUTCOME, LOSS_OUTCOME]}}
    if pattern:
        q["pattern"] = pattern
    try:
        raced = list(coll.find(q, {"_id": 0}))
    except Exception as exc:
        log.warning("chart-maps: winners query failed: %s", exc)
        return {"tiles": [], "note": "pattern ledger unavailable"}

    def _already_past(o: dict) -> bool:
        t, c = _num(o.get("target")), _num(o.get("obs_close"))
        return t is not None and c is not None and c >= t

    usable = [o for o in raced if not _already_past(o)]
    # Ajay 2026-08-16: "Also the Minervini one that have been successfull to
    # learn and memorize charts." The ledger records is_candidate at OBSERVATION
    # time, so this is what the trend template said then — not a hindsight
    # relabel from today's scan.
    if minervini_only:
        usable = [o for o in usable if o.get("is_candidate")]
    wins = [o for o in usable if o.get("outcome") == WIN_OUTCOME]
    losses = [o for o in usable if o.get("outcome") == LOSS_OUTCOME]
    wins.sort(key=lambda o: str(o.get("et_date") or ""), reverse=True)

    tiles = []
    for i, o in enumerate(wins):
        sym = (o.get("symbol") or "").upper()
        confirm = str(o.get("confirmed_date") or o.get("et_date") or "")[:10]
        if not sym or not confirm:
            continue
        neck, tgt, stp = _num(o.get("neckline")), _num(o.get("target")), _num(o.get("stop"))
        lines = []
        if neck is not None:
            lines.append({"price": neck, "label": "BREAKOUT", "tone": "buy"})
        if tgt is not None:
            lines.append({"price": tgt, "label": "TARGET", "tone": "target"})
        if stp is not None:
            lines.append({"price": stp, "label": "STOP", "tone": "stop"})

        gain = _num(o.get("max_gain_pct"))
        bto = o.get("bars_to_outcome")
        stats = [{"k": "Pattern", "v": _pattern_label(o.get("pattern"))},
                 {"k": "Confirmed", "v": confirm},
                 {"k": "Best gain", "v": f"+{gain:.1f}%" if gain is not None else "—"},
                 {"k": "Bars to target", "v": str(bto) if bto is not None else "—"}]
        rs = _num(o.get("rs_rank"))
        if rs is not None:
            stats.append({"k": "RS then", "v": str(int(rs))})

        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "breakout"),
            "bars": [],
            # Enough bars after the confirmation to show the resolution.
            "_bars": {"around": confirm,
                      "pad_after": int(o.get("bars_to_outcome") or 21) + 12},
            "bands": [],
            "lines": lines,
            "markers": [{"date": confirm, "label": "confirmed", "kind": "confirm"}],
            "stats": stats,
            "why": (f"{_pattern_label(o.get('pattern'))} — hit target in "
                    f"{bto} bars" if bto is not None
                    else f"{_pattern_label(o.get('pattern'))} — reached target"),
            "theme": _theme(sym),
            "badges": ([{"text": "Target hit", "tone": "good"}]
                       + ([{"text": "SEPA qualifier", "tone": "info"}]
                          if o.get("is_candidate") else [])
                       + ([{"text": "Buyable then", "tone": "good"}]
                          if o.get("is_buyable") else [])),
            "pattern": o.get("pattern"),
            # Already sorted newest-first; a descending score preserves that
            # order through _finish's shared sort.
            "_score": float(len(wins) - i),
        })

    return {"tiles": _finish(tiles, limit, themes_first=False, days=days,
                             min_tier="any")[0],
            "record": _winner_record(usable, wins, losses),
            "excluded_already_past_target": len(raced) - len(usable),
            "patterns": sorted({o.get("pattern") for o in usable if o.get("pattern")})}


def _winner_record(usable: list, wins: list, losses: list) -> dict:
    """Per-pattern wins vs stop-firsts. Never a cross-pattern ranking."""
    by: dict[str, dict] = {}
    for o in usable:
        p = o.get("pattern") or "unknown"
        rec = by.setdefault(p, {"pattern": p, "label": _pattern_label(p),
                                "wins": 0, "losses": 0})
        rec["wins" if o.get("outcome") == WIN_OUTCOME else "losses"] += 1
    for rec in by.values():
        n = rec["wins"] + rec["losses"]
        rec["n"] = n
        rec["win_pct"] = round(100.0 * rec["wins"] / n, 1) if n else None
    return {
        "overall": {"wins": len(wins), "losses": len(losses),
                    "n": len(usable),
                    "win_pct": (round(100.0 * len(wins) / len(usable), 1)
                                if usable else None)},
        "by_pattern": sorted(by.values(), key=lambda r: -r["n"]),
        "caveat": ("Wins are target-before-stop within 21 bars. Stop brackets "
                   "differ ~2x between patterns, so these win rates are NOT "
                   "comparable across patterns — read each against its own "
                   "target and stop distance."),
    }


# ---------------------------------------------------------------------------
# dispatch
# ---------------------------------------------------------------------------

def earnings_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT) -> dict:
    """Institutional volume around TODAY's earnings print.

    Ajay 2026-08-19: *"I need a tracker on the Chart maps page a new tab..
    Where it tracks earnings that had huge instituonal volume. Like BULL for
    example and TGT"*.

    Detection lives in `chart_maps/earnings.py`, which reuses the existing
    earnings stack (`sepa/earnings_watch` for the calendar, the shared
    `earnings_picks.reaction_read` to anchor the reaction bar) rather than
    standing up a second one. This function only turns rows into tiles.

    REACTED tiles come first, then UPCOMING. Grouped rather than interleaved by
    size: a name whose numbers are out and one carrying a binary event tonight
    are different decisions, and sorting them together would make him read
    every badge to tell which is which.
    """
    from . import earnings as E

    try:
        data = E.scan()
    except Exception as exc:
        log.warning("chart-maps: earnings scan failed: %s", exc)
        return {"tiles": [], "note": "earnings data unavailable"}

    tiles = []
    groups = [(E.REACTED, data.get("reacted") or []),
              (E.UPCOMING, data.get("upcoming") or [])]
    rank = 0
    for phase, rows in groups:
        for r in rows:
            sym = (r.get("symbol") or "").upper()
            if not sym:
                continue
            rank += 1
            gap = _num(r.get("gap_pct"))
            chg = _num(r.get("change_pct"))
            loc = _num(r.get("close_loc"))
            vr = _num(r.get("vol_ratio"))
            dv = _num(r.get("dollar_vol"))

            stats = [
                {"k": "Volume", "v": f"{vr:.1f}x" if vr is not None else "—"},
                {"k": "$ traded", "v": _usd_short(dv)},
                {"k": "Day", "v": f"{chg:+.1f}%" if chg is not None else "—"},
                # The discriminator. 1.00 = closed on the high.
                {"k": "Close in range", "v": f"{loc:.2f}" if loc is not None else "—"},
            ]
            if gap is not None:
                stats.append({"k": "Gap", "v": f"{gap:+.1f}%"})
            sp = _num(r.get("surprise_pct"))
            if sp is not None:
                stats.append({"k": "EPS surprise", "v": f"{sp:+.0f}%"})

            if phase == E.REACTED:
                badges = [{"text": "Reported today", "tone": "good"}]
                # A gap DOWN that closed near the high is the TGT signature and
                # the most informative thing on the tile — institutions did not
                # just buy, they bought what everyone else was selling.
                if gap is not None and gap < -0.5:
                    badges.append({"text": "Bought the gap down", "tone": "good"})
                why = (f"reported today, {chg:+.1f}% on {vr:.1f}x volume, "
                       f"closed at {loc:.2f} of its range"
                       if None not in (chg, vr, loc) else "institutional buying on the report")
            else:
                badges = [{"text": "Reports " + (r.get("reports_in") or "today"),
                           "tone": "warn"}]
                why = (f"{chg:+.1f}% on {vr:.1f}x volume INTO a print that lands "
                       f"{r.get('reports_in') or 'today'}"
                       if None not in (chg, vr) else "accumulation into the print")

            tiles.append({
                "symbol": sym,
                "name": _name_for(sym),
                # Setup tab, matching the zone tiles (Ajay 2026-08-17).
                "href": _href(sym, "supply"),
                "bars": [],
                "bands": [],
                "lines": ([{"price": _num(r.get("prev_close")), "label": "PRIOR CLOSE",
                            "tone": "neutral"}]
                          if _num(r.get("prev_close")) is not None else []),
                "markers": [{"date": r.get("date"), "label": "earnings",
                             "kind": "confirm"}] if r.get("date") else [],
                "stats": stats,
                "why": why,
                "theme": _theme(sym),
                "badges": badges,
                "phase": phase,
                "_score": float(1000 - rank),
            })

    short = tiles[:limit + BAR_BUFFER]
    _attach_bars(short, days)
    out = [t for t in short if t.get("bars")][:limit]
    for t in out:
        t.pop("_score", None)
        t.pop("_bars", None)
    return {
        "tiles": out,
        "as_of": data.get("as_of"),
        "criteria": data.get("criteria"),
        "counts": {"reacted": len(data.get("reacted") or []),
                   "upcoming": len(data.get("upcoming") or []),
                   "calendar_names": data.get("calendar_names")},
        "note": ("Same-day only: names that reported today, and names reporting "
                 "after today's close that institutions are buying into. "
                 "Buying only — distribution is not shown."),
    }


def ipo_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
              themes_first: bool = False,
              min_tier: str = DEFAULT_MIN_TIER) -> dict:
    """🆕 IPOs ≤2y — the recent-listing population, newest first.

    Ajay 2026-09-20: *"Can you build be an IPO tab of the hot sectors
    please?"* / *"IPO of hot sector theme of stocks and then add them as a tab
    in Chart maps"* / *"Also potential future IPOs coming up if stocktwitz has"*.

    The read lives in `chart_maps/ipo.py` — the ≤2y bound is `sepa.ipo_age`'s
    (TLSW p.260) imported, and every claimed listing date is corroborated
    against Finnhub's IPO calendar and the price frame's first bar before it
    becomes a tile. This function only turns rows into tiles.

    FLAT, not grouped by sector (his call): ten of this app's seventeen themes
    have no recent listing at all, so a grouped board would be mostly empty
    headings. `themes_first` and `min_tier` are therefore accepted (the
    dispatcher hands every tab the same controls) and NOT applied — the served
    `criteria` says so out loud rather than letting a control that does
    nothing look like one that did something.

    Nothing here is measured and nothing here orders, gates or enters.
    """
    from . import ipo as IPO

    try:
        data = IPO.build(limit=limit + BAR_BUFFER, days=days)
    except Exception as exc:
        log.warning("chart-maps: ipo build failed: %s", exc)
        return {"tiles": [], "upcoming": [], "counts": {}, "note": IPO.NOTE,
                "corroboration": {"available": False,
                                  "reason": f"IPO read failed: {exc}",
                                  "trailing_from": None, "forward_to": None}}

    rows = data.get("rows") or []
    # ONE projected Mongo read for the whole board — the same snapshot the
    # falling-knife gate reads, never a second sales computation.
    sales: dict = {}
    try:
        from sepa import research as R
        sales = R.sales_snapshot([r["symbol"] for r in rows]) or {}
    except Exception as exc:
        log.debug("chart-maps ipo: sales snapshot failed: %s", exc)

    tiles = []
    for rank, r in enumerate(rows):
        sym = r["symbol"]
        d1 = _num(r.get("day1_pct"))
        w1 = _num(r.get("week1_pct"))
        tier = ((sales.get(sym) or {}).get("sales") or {}).get("tier")

        badges = [{"text": f"Recent IPO \u2264{IPO.RECENT_YEARS}y", "tone": "good"}]
        if r.get("recycled"):
            badges.append({"text": "\u2733\ufe0e recycled ticker", "tone": "warn"})
        if r.get("status") == IPO.UNCORROBORATED:
            badges.append({"text": "calendar: no record", "tone": "warn"})

        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "supply"),
            "bars": [],
            "bands": [],
            "lines": [],
            "markers": ([{"date": r.get("day1_date") or r.get("claimed"),
                          "label": "listed", "kind": "confirm"}]
                        if (r.get("day1_date") or r.get("claimed")) else []),
            "stats": [
                {"k": "Listed", "v": r.get("claimed") or "\u2014"},
                {"k": "Days since",
                 "v": str(r["days_since"]) if r.get("days_since") is not None else "\u2014"},
                {"k": "Theme", "v": _theme(sym) or "\u2014"},
                # The labels state the BASIS. Neither number is the pop off the
                # OFFER price — this app does not hold offer prices — and a
                # stat called "Day 1" would have read as exactly that.
                {"k": "Day-1 open\u2192close",
                 "v": f"{d1:+.1f}%" if d1 is not None else "\u2014"},
                {"k": "Week-1 vs day-1 open",
                 "v": f"{w1:+.1f}%" if w1 is not None else "\u2014"},
                {"k": "Sales tier", "v": tier or "\u2014"},
            ],
            "why": r.get("why") or "",
            "theme": _theme(sym),
            "badges": badges,
            "phase": r.get("status"),
            "recycled": bool(r.get("recycled")),
            "ipo_status": r.get("status"),
            "_score": float(1000 - rank),
        })

    short = tiles[:limit + BAR_BUFFER]
    _attach_bars(short, days)
    out = [t for t in short if t.get("bars")][:limit]
    for t in out:
        t.pop("_score", None)
        t.pop("_bars", None)
    return {
        "tiles": out,
        "upcoming": data.get("upcoming") or [],
        "counts": data.get("counts") or {},
        "corroboration": data.get("corroboration") or {},
        "as_of": data.get("as_of"),
        "criteria": (
            f"Every in-universe name whose listing date is inside the last "
            f"{IPO.TRAILING_DAYS} days, newest first. Flat \u2014 not grouped by "
            "sector, and neither the theme spread nor the liquidity floor is "
            "applied on this tab."),
        "note": data.get("note") or IPO.NOTE,
    }


def key_level_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                    universe: str = "full", themes_first: bool = False,
                    sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                    ctx: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    """🔑 Key Levels — names near a LOWER key level, closest first.

    Ajay 2026-09-28: *"Also create me tab for keylevel main. Sort them by
    stocks that are near lower keylevels"*.

    The closed-bar half (levels, the last-bar read, the 50-bar turnover) is
    memoised per session in `chart_maps.key_levels_tab`; this ranks it against
    ONE universe `bulk_snapshot` and hands that map, the clock and the ONE
    first-seen read to `board()` through `ctx`, so the 🔑 badge and the drawn
    🔑 line read the same row at the same minute. Turnover = the scan row's,
    else the closed frame's `quick_bounce.avg_dollar_vol` (same formula); a
    name with neither is counted `no_turnover`, never called thin.

    UNMEASURED and display only — an order by distance, not a signal.
    """
    from chart_maps import key_levels_tab as KLT
    from supply_demand import key_levels as KL

    now_et = (now or datetime.now(ET)).astimezone(ET)
    session = KLT.session_for(now_et)
    got = KLT.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": KLT.WARMING_NOTE,
                "key_levels_board": KLT.warming_block(now=now_et)}
    entry = got["entry"]
    raw = _bulk_snaps(entry["syms"])                                # the ONE fan-out
    first_seen = KL.read_first_seen(session.isoformat())            # ONE read, shared with the decorator
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et, first_seen=first_seen)
    ph = KL.phase(now_et, session)
    ranked, counts = KLT.rank(entry, raw, now=now_et, first_seen=first_seen)
    try:
        from sepa import scanner
        latest = scanner.load_latest() or {}
        scan_by_sym = {r.get("symbol"): r for r in (latest.get("all_results") or [])
                       if isinstance(r, dict) and r.get("symbol")}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("key_level_tiles: scan rows unavailable: %s", exc)
        scan_by_sym = {}
    tiles = []
    for r in ranked:
        sym = r["symbol"]
        m = tile_metrics(scan_by_sym.get(sym) or {})
        if m.get("avg_turnover") is None:
            # No scan row (a third of the universe, every pinned ETF): the
            # closed frame's 50-bar close x volume — the same formula.
            m["avg_turnover"] = r.get("avg_dollar_vol_50")
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r.get("ref_close"),
                      "bands": [], "lines": [], "markers": [], "stats": [],
                      "badges": [{"text": r["near"]["text"], "tone": "muted"}],
                      "key_level_near": r["near"],
                      **published_metrics(m), "_m": dict(m),
                      "_score": -abs(r["near"]["distance_pct"])})
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    no_turnover = (sum(1 for t in tiles if t["_m"].get("avg_turnover") is None)
                   if floor_on else 0)
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts = {**counts, "no_turnover": no_turnover,
              "dropped_thin": meta["dropped_thin"] - no_turnover, "shown": len(out)}
    return {"tiles": out, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": counts["ranked"] - meta["dropped_thin"],
            "note": KLT.EMPTY_NOTE if not out else KLT.NOTE,
            "key_levels_board": KLT.ready_block(
                counts, now=now_et, session=session, ph=ph,
                sort_label=None if sort == DEFAULT_SORT else SORTS.get(sort),
                themes_first=themes_first, built_at=entry.get("built_at"))}


# 🏎️ the header's floor buckets, keyed by `dual_momentum_tab.floor_rank`
_DM_FLOOR_BUCKET = {0: "held", 1: "floor_unknown", 2: "swept", 3: "broken"}

# 🏎️ The tile spread goes through `published_metrics` (ATTACH_OWNED_KEYS) like
# every other builder: copying tile_metrics' `explosive: None` /
# `band_structure: None` onto the tile made both attachers skip every leader
# (LIVE 2026-09-29: 80/80 tiles with no 🪜 / 🧨 read). `_m` keeps every column.
_DM_ATTACH_OWNED = ATTACH_OWNED_KEYS


def dm_zone_bands(zone) -> list[dict]:
    """The 🏎️ tile's two zone bands from a DMT.zone_read block: the demand band
    (with its served pad) and the first lid. [] when there is no demand band.

    Extracted 2026-12-18 so the SEPA card charts (chart_maps/card_charts.py)
    draw the SAME bands as the Dual Momentum tile from one helper; dict keys,
    key order and values are exactly what the DM builder appended inline.
    """
    if not isinstance(zone, dict):
        return []
    dem = zone.get("demand")
    if not isinstance(dem, dict):
        return []
    out = [{"kind": "demand", "lo": float(dem["lo"]),
            "hi": float(dem["hi"]), "label": "demand",
            **LP.pad_fields(dem)}]
    room = zone.get("room") or {}
    room = room if isinstance(room, dict) else {}
    if _num(room.get("target_lo")) is not None and _num(room.get("target_hi")) is not None:
        out.append({"kind": "supply", "lo": float(room["target_lo"]),
                    "hi": float(room["target_hi"]), "label": "first lid"})
    return out


def _attach_dm_surges(tiles: list[dict], notes) -> None:
    """📝 Copy the memo's surge / breakout notes onto the SHOWN tiles: the tile
    block as `dm_surges`, its `{date, kind}` markers appended to `markers`.
    Every tile's block is built first and applied only when all succeeded, so
    a failure leaves every tile as it was. Never mutates `notes`."""
    from chart_maps import dm_surges as DS
    by_sym = (notes or {}).get("by_sym") if isinstance(notes, dict) else None
    if not by_sym:
        return
    staged = []
    for t in tiles:
        bars = t.get("bars") or []
        if not bars:
            continue
        got = DS.tile_block(by_sym.get(t.get("symbol")),
                            first_bar=bars[0].get("t"), last_bar=bars[-1].get("t"),
                            drawn_bars=len(bars))
        if got:
            staged.append((t, got))
    for t, got in staged:
        t["dm_surges"] = got["block"]
        t["markers"] = list(t.get("markers") or []) + list(got["markers"])


def dual_momentum_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                        themes_first: bool = THEMES_FIRST_DEFAULT,
                        sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                        ctx: Optional[dict] = None, now: Optional[datetime] = None,
                        dm_filters: Optional[str] = None,
                        dm_mode: Optional[str] = None) -> dict:
    """🏎️ Dual Momentum — the Dual Momentum page's leaders, each drawn with the
    demand engine's nearest band, first lid, room, floor and 🎯 gate read.

    Ajay 2026-09-29: *"Can you pull these in to chart maps and add the demand
    zones logic to these?"* + *"I want a toggle and also the check boxes we
    have like AMD and supple and demand zones computing and also key levels"*.

    THE POOL is `sepa.dual_momentum.compute(top_n=LIMIT_MAX)` with the page's
    own defaults, memoised per scan generation in
    `chart_maps.dual_momentum_tab` (the engine is never re-ranked here; the
    page's rank rides on every tile). ONE `_bulk_snaps` for the pool, handed
    to `board()` through `ctx`. ONE `zone_store.load_latest`, handed BOTH to
    the zone read and to the 🎯 read (`attach_enterable(docs=…)`, pre-cut), so
    the two can never read two store generations.

    ORDER. Default = the page's rank. `nearest_demand` (📍) = floor intact →
    unknown → swept → broken → no band, closest first, rank breaks ties. Both
    are applied PRE-CUT over the ≤80 pool, so the toggle decides which tiles
    reach the page; neither is an explicit `_finish` sort, so the theme lead
    still applies when its box is ticked.

    FILTERS (Ajay 2026-09-29: *"Can you add AMD raided and near demand zone
    and near lower Key level filters to dual momentum please"*). `dm_filters`
    = "amd,zone,level" (AND). Each box is an existing read over the WHOLE pool,
    applied BEFORE the order and the cut: 🌀 `hottest_amd.attach` (the AMD
    Raided tab's stored grade), 📍 `dm_zone.gate.prox_ok` (the 🎯 read), 🔑
    the Key Levels tab's `build` / `rank`. A name with no read for a ticked
    box is hidden and counted "not read". The per-box counts are computed on
    every ready request; a view only — it gates, pushes and enters nothing.
    `dm_mode` (Ajay 2026-09-29: "How can I see all of these? at the same
    time?"): ANY (default) = a leader passing any ticked box shows; "all" =
    every ticked box must pass. Each shown leader carries a served badge per
    ticked box it passes (`DMT.filter_badges` off its `dm_filter`).

    UNMEASURED and display only — nothing gates, pushes, sizes or enters.
    """
    import copy
    from chart_maps import dual_momentum_tab as DMT
    from chart_maps import key_levels_tab as KLT
    from supply_demand import enterable as EN
    from supply_demand import key_levels as KL

    now_et = (now or datetime.now(ET)).astimezone(ET)
    got = DMT.cached_or_warm(now=now_et, pool_n=LIMIT_MAX)
    if got["state"] == "no_scan":
        return {"tiles": [], "note": DMT.NO_SCAN_NOTE,
                "dual_momentum_board": DMT.no_scan_block()}
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": DMT.WARMING_NOTE,
                "dual_momentum_board": DMT.warming_block()}
    if got["state"] == "error":
        return {"tiles": [], "note": DMT.error_note(got.get("reason")),
                "dual_momentum_board": DMT.error_block(got.get("reason"))}
    # The memo is shared across requests: nothing below (the tile skeleton,
    # tile_metrics, _finish popping keys) may ever reach a memoised dict.
    # 📝 The surge notes are left out of the copy and read BY REFERENCE: only
    # `DS.tile_block` / `DS.board_block` read them, and both return fresh dicts.
    entry = copy.deepcopy({k: v for k, v in got["entry"].items() if k != "surges"})
    surge_notes = got["entry"].get("surges")
    picks = [p for p in entry.get("picks") or [] if isinstance(p, dict) and p.get("symbol")]
    scan_rows = entry.get("scan_rows") or {}
    syms = [str(p["symbol"]).upper() for p in picks]
    raw = _bulk_snaps(syms)                                        # the ONE fan-out
    session = KLT.session_for(now_et)
    first_seen = KL.read_first_seen(session.isoformat())            # ONE read, shared with the decorator
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et, first_seen=first_seen)

    # v2 (DM_V2_ON, spec 2026-12-24 §5.1): the entry says which version built it. A research name is unranked: a
    # muted chip, never the rank chip coloured good; status / reasons / tags are the engine's, copied.
    v2 = entry.get("served_version") == DMT.V2
    tiles = []
    by_sym: dict = {}
    for i, p in enumerate(picks):
        sym = str(p["symbol"]).upper()
        row = scan_rows.get(sym) or {}
        m = tile_metrics(row)
        t = {"symbol": sym, "name": p.get("name") or _name_for(sym),
             "href": _href(sym), "theme": _theme(sym),
             "last_close": _f(row.get("last_close")),
             "bars": [], "lines": [], "markers": [], "bands": [],
             "badges": [DMT.rank_badge_v2(p) if v2 else
                        {"text": DMT.RANK_CHIP_FMT.format(rank=p.get("rank")), "tone": "good"}],
             "stats": DMT.dm_stats(p),
             "dual_momentum": {k: (_num(p.get(k)) if isinstance(p.get(k), float) else p.get(k))
                               for k in (
                 "rank", "score", "return_1m", "return_3m", "return_6m", "return_12m",
                 "return_gate", "abs_mom_pass", "beats_spy", "rs_rank", "stage",
                 "is_sepa_candidate")},
             **published_metrics(m),
             "_m": dict(m)}
        if v2:
            t["dual_momentum"].update(
                status=p.get("status"), reasons=list(p.get("reasons") or []), tags=list(p.get("tags") or []),
                rank_12_1=p.get("rank_12_1"), return_12_1=_num(p.get("return_12_1")),
                order=p.get("rank") if p.get("rank") is not None else i + 1)
        tiles.append(t)
        by_sym[sym] = p

    # ONE zone read, feeding the zone read below AND the 🎯 read.
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual_momentum_tiles: zone_store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    live = _live_from_snaps(tiles, raw)
    attach_enterable(tiles, kind=EN.KIND_BY_TAB["dual_momentum"], live=live, docs=docs)

    for t in tiles:
        sym = t["symbol"]
        doc = docs.get(sym) or {}
        snap = (live or {}).get(sym) or {}
        prev = _f(snap.get("prev_day_close"))
        if prev is None:
            prev = _f(doc.get("prev_close"))
        zone = DMT.zone_read(_explosive_px(t), doc, t.get("enterable"), prev_close=prev)
        dem = zone.get("demand")
        if isinstance(dem, dict):
            t["bands"].extend(dm_zone_bands(zone))
            t["_bars"] = {"days": _zone_window(_stored_band(doc, dem), days)}
        t["badges"].append(DMT.zone_badge(zone, _dist_badge))
        t["stats"].extend(DMT.zone_stats(zone))
        t["why"] = (DMT.why_text_v2 if v2 else DMT.why_text)(by_sym[sym], zone)
        t["dm_zone"] = zone

    # The counts are over the WHOLE pool, before any filter.
    counts = {k: 0 for k in DMT.COUNT_KEYS}
    counts["pool"] = len(tiles)
    for t in tiles:
        z = t["dm_zone"]
        reason = z.get("reason")
        if reason == "ok":
            counts["with_band"] += 1
            # bucketed by the SAME rank the 📍 order uses: held 0, unknown 1,
            # swept 2, broken 3 (a future state ranks with broken, never held)
            counts[_DM_FLOOR_BUCKET[DMT.floor_rank(z.get("floor"))]] += 1
        elif reason in counts:
            counts[reason] += 1

    # 🌀 / 📍 / 🔑 — every read over the whole pool, BEFORE the order and the cut.
    active = DMT.parse_filters(dm_filters)
    mode = DMT.parse_mode(dm_mode)
    try:
        amd_cells, amd_summary = DMT.amd_reads(syms, now=now_et)          # ONE sweep read
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual_momentum_tiles: AMD read failed: %s", exc)
        amd_cells, amd_summary = {}, {"available": False, "error": str(exc)[:200]}
    try:
        lv_reads, lv_err = DMT.key_level_reads(syms, raw, now=now_et, first_seen=first_seen)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual_momentum_tiles: key-level read failed: %s", exc)
        lv_reads, lv_err = {}, (str(exc)[:200] or "unknown")
    for t in tiles:
        fsym = t["symbol"]
        t["dm_filter"] = DMT.tile_filter((amd_cells or {}).get(fsym), t["dm_zone"],
                                         (lv_reads or {}).get(fsym))
    filters = DMT.filters_block([t["dm_filter"] for t in tiles], active, pool=len(tiles),
                                amd_summary=amd_summary, level_error=lv_err, mode=mode)
    if active:
        tiles = [t for t in tiles if DMT.passes(t["dm_filter"], active, mode)]
        for t in tiles:
            t["badges"].extend(DMT.filter_badges(t["dm_filter"], active))

    nearest = sort == DMT.SORT_NEAREST_DEMAND
    sort_unavailable = None
    cap_sort = None
    if nearest:
        tiles.sort(key=lambda x: DMT.nearest_demand_key(
            x["dm_zone"], x["dual_momentum"].get("order", x["dual_momentum"]["rank"]), x["symbol"]))
        if not any(isinstance(x["dm_zone"].get("demand"), dict) for x in tiles):
            sort_unavailable = DMT.NEAREST_SORT_UNAVAILABLE
    elif sort in DMT.CAP_SORTS:
        # 💰 (Ajay 2026-09-29: "Also a sort by market cap please") — the WHOLE
        # pool after the filters, BEFORE the cut, exactly like 📍. ONE cached
        # cap read (the weekly shares cache, no provider call), only when this
        # order is asked for. No cap -> last in both directions; rank breaks
        # ties. Display only: the cap gates, pushes and enters nothing here.
        caps = DMT.market_caps([x["symbol"] for x in tiles])
        largest = sort == DMT.SORT_MARKET_CAP
        tiles.sort(key=lambda x: DMT.market_cap_key(
            caps.get(x["symbol"]), x["dual_momentum"].get("order", x["dual_momentum"]["rank"]), x["symbol"],
            largest_first=largest))
        for x in tiles:
            x["dm_market_cap"] = caps.get(x["symbol"])
            x["stats"].append({"k": "Cap", "v": _usd_short(caps.get(x["symbol"]))})
        cap_sort = DMT.cap_block(caps, [x["symbol"] for x in tiles], sort)
    else:
        tiles.sort(key=lambda x: DMT.rank_key(x["dual_momentum"].get("order", x["dual_momentum"]["rank"]),
                                              x["symbol"]))
    for i, t in enumerate(tiles):
        t["_score"] = float(len(tiles) - i)

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier, snaps=raw)
    # 📝 Surge and breakout notes (Ajay 2026-12-20) — AFTER the bar attach, on the
    # shown tiles only: dict copies off the memo, no read, fetch, sort or filter.
    surge_board = None
    try:
        _attach_dm_surges(out, surge_notes)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual_momentum_tiles: surge notes not attached: %s", exc)
    try:
        from chart_maps import dm_surges as DS
        surge_board = DS.board_block(surge_notes)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual_momentum_tiles: surge notes block failed: %s", exc)
    gex_as_of = _gex_decor(out, "demand")
    counts["dropped_thin"] = meta["dropped_thin"]
    counts["shown"] = len(out)
    # ⏭️ Next in line (Ajay 2026-12-19, "for 2 Yes"): ranks LIMIT_MAX+1 .. off the
    # SAME memo entry — a fact block; no filter, sort, cut, snapshot or zone read.
    from chart_maps import dm_next as DN
    if v2:
        nxt = DN.block(entry.get("next") or [], pool=LIMIT_MAX,
                       streak=entry.get("next_streak"), href_fn=_href,
                       top=entry.get("picks") or [], old_ranking=True)
    else:
        nxt = DN.block(entry.get("next") or [], pool=LIMIT_MAX,
                       streak=entry.get("next_streak"), href_fn=_href,
                       top=entry.get("picks") or [])
    return {"tiles": out, **meta,
            "sort_unavailable": meta.get("sort_unavailable") or sort_unavailable,
            "matched": len(tiles) - meta["dropped_thin"],
            "scanned": entry.get("universe_size"),
            "generated_at": entry.get("generated_at"),
            "scan_generated_at": entry.get("scan_generated_at"),
            "gex_as_of": gex_as_of,
            "note": (DMT.filter_empty_note(active, counts["pool"], mode)
                     if (active and picks and filters["shown"] == 0)
                     else (DMT.NOTE if picks else (DMT.V2_EMPTY_NOTE if v2 else DMT.EMPTY_NOTE))),
            "disclaimer": DMT.DISCLAIMER,
            "dual_momentum_board": DMT.ready_block(counts, entry=entry, sort=sort,
                                                   themes_first=themes_first,
                                                   filters=filters, cap_sort=cap_sort,
                                                   next_in_line=nxt,
                                                   surge_notes=surge_board)}


def ath_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
              universe: str = "full", themes_first: bool = False,
              sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
              ctx: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    """🏔️ ATH — names at their all-time high, or slipping under a recent high.

    Ajay 2026-09-29: *"Can you give me a new tab - for all the stocks that are
    reaching all time highs? call it ATH. Once some of them are going below
    their ATH or 52 Week Highs.."*

    Built like 🔑 Key Levels: the closed-bar half (the all-time / 52-week high,
    the 50-day, the turnover) is memoised per session in `chart_maps.ath_tab`;
    this ranks it against ONE universe `bulk_snapshot` and hands that map and
    the clock to `board()` through `ctx`. `sort` picks the served group: the
    tab-scoped `slipping` key = ↘️ Slipping, anything else = 🏔️ At ATH. The
    group's own order rides on `_score`; neither key is an explicit `_finish`
    sort.

    UNMEASURED and display only — a distance and a date, not a signal.
    """
    from chart_maps import ath_tab as ATH
    from supply_demand import key_levels as KL

    now_et = (now or datetime.now(ET)).astimezone(ET)
    group = ATH.GROUP_SLIP if sort == ATH.SORT_SLIPPING else ATH.GROUP_AT
    session = ATH.session_for(now_et)
    got = ATH.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": ATH.WARMING_NOTE,
                "ath_board": ATH.warming_block(now=now_et, group=group)}
    entry = got["entry"]
    raw = _bulk_snaps_fanout(entry["syms"])           # the ONE universe snapshot, chunks side by side
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    ph = KL.phase(now_et, session)
    rows, counts = ATH.rank(entry, raw, now=now_et, group=group)
    try:
        from sepa import scanner
        latest = scanner.load_latest() or {}
        scan_by_sym = {r.get("symbol"): r for r in (latest.get("all_results") or [])
                       if isinstance(r, dict) and r.get("symbol")}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("ath_tiles: scan rows unavailable: %s", exc)
        scan_by_sym = {}
    tiles = []
    for i, r in enumerate(rows):
        sym = r["symbol"]
        m = tile_metrics(scan_by_sym.get(sym) or {})
        if m.get("avg_turnover") is None:
            # No scan row: the closed frame's 50-bar close x volume — the same
            # formula (the 🔑 Key Levels pattern).
            m["avg_turnover"] = r.get("adv50")
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r.get("ref_close"),
                      "bands": [], "markers": [],
                      "lines": ATH.tile_lines(r), "stats": ATH.tile_stats(r),
                      "badges": [ATH.tile_badge(r)], "why": ATH.why_text(r),
                      "ath": dict(r["ath"]),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(rows) - i)})
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    no_turnover = (sum(1 for t in tiles if t["_m"].get("avg_turnover") is None)
                   if floor_on else 0)
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts = {**counts, "no_turnover": no_turnover,
              "dropped_thin": meta["dropped_thin"] - no_turnover, "shown": len(out)}
    history = {**(entry.get("history") or {}), "filling": ATH.filling()}
    empty_note = ATH.EMPTY_NOTE_SLIP if group == ATH.GROUP_SLIP else ATH.EMPTY_NOTE_AT
    return {"tiles": out, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": len(rows) - meta["dropped_thin"],
            "note": empty_note if not out else ATH.NOTE,
            "ath_board": ATH.ready_block(counts, now=now_et, session=session, ph=ph,
                                         group=group, built_at=entry.get("built_at"),
                                         history=history)}


def resiliency_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                     universe: str = "full", themes_first: bool = False,
                     sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                     ctx: Optional[dict] = None, now: Optional[datetime] = None,
                     res_filters: Optional[str] = None,
                     res_mode: Optional[str] = None) -> dict:
    """🛡️ Resiliency — names that held up on the market-moving data days, and
    names whose last session or pre-market tape is bullish on real volume.

    Ajay 2026-09-30: *"Can you build me a new tab- Resileincy. This is to help
    me with #1 - Stocks that are not going to by more than 0.5% during a T1
    event like FOMC or any others like todays Inflation and GDP track T2s as
    well. #3 - Tape is positive and bullish EOD or Pre market. but volume has
    to be accounted for. We have all of this data already."*

    Built like 🏔️ ATH: the closed-bar half is memoised per session in
    `chart_maps.resiliency_tab`; this ranks it against ONE universe
    `bulk_snapshot` (+ the benchmark) and hands that map and the clock to
    `board()` through `ctx`. The order rides on `_score`; the pool is cut to
    `LIMIT_MAX * TAPE_POOL_MULT` after the liquidity floor so the 🧨 attach
    reads at most that many names. UNMEASURED and display only.
    """
    from chart_maps import dual_momentum_tab as DMT
    from chart_maps import resiliency_tab as RES
    from supply_demand import key_levels as KL

    now_et = (now or datetime.now(ET)).astimezone(ET)
    session = RES.session_for(now_et)
    got = RES.cached_or_warm(universe, now=now_et)
    if got["state"] in ("warming", "error"):
        # no read yet: an explicit tab key is honoured, `default` serves as 🛡️ T1
        w_sort = sort if sort in RES.TAB_SORTS else RES.SORT_T1
        w_sorts = RES.served_sorts(RES.SORT_T1, today_label=RES.today_sort_label(
            RES.today_mode(now_et)["mode"]))
        if got["state"] == "warming":
            return {"tiles": [], "warming": True, "note": RES.WARMING_NOTE,
                    "res_sort": w_sort, "res_sorts": w_sorts,
                    "resiliency_board": RES.warming_block(now=now_et, sort=w_sort)}
        return {"tiles": [], "note": RES.error_note(got.get("reason")),
                "res_sort": w_sort, "res_sorts": w_sorts,
                "resiliency_board": RES.error_block(got.get("reason"), now=now_et, sort=w_sort)}
    entry = got["entry"]
    _syms = list(entry["syms"])
    _seen = set(_syms)
    # the ONE universe snapshot (+ SPY and the equal-weight RSP for the 📅 market line)
    raw = _bulk_snaps_fanout(_syms + [s for s in (RES.BENCH, RES.EW_BENCH) if s not in _seen])
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    ph = KL.phase(now_et, session)
    # the baseline is only aggregated when the pre-market volume leg is compared
    # (RES.PM_VOLUME_VERIFIED — his call, fix round 2026-09-30)
    pm = (RES.pm_cached_or_warm(entry["syms"], session)
          if ph == "pre" and RES.PM_VOLUME_VERIFIED else None)
    active = RES.parse_filters(res_filters)
    mode = DMT.parse_mode(res_mode)
    rows, counts, filters, today, sort_unavailable = RES.rank(
        entry, raw, pm, now=now_et, sort=sort, active=active, mode=mode)
    # the served sort is the RESOLVED explicit key (never `default` from this tab)
    _rk = dict(mode=today.get("mode"), n_read=today.get("read"),
               n_growth=counts.get("growth_ranked"))
    served, _su = RES.resolve_sort(sort, **_rk)
    dflt, _su = RES.resolve_sort(RES.DEFAULT_SORT_KEY, **_rk)
    res_sorts = RES.served_sorts(dflt, today_label=RES.today_sort_label(
        today.get("mode"), bool(today.get("data_pre"))))
    try:
        from sepa import scanner
        # READ-ONLY: the shared parse (one per scan write) — never mutate it or its rows
        latest = scanner.load_latest_shared() or {}
        scan_by_sym = {r.get("symbol"): r for r in (latest.get("all_results") or [])
                       if isinstance(r, dict) and r.get("symbol")}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("resiliency_tiles: scan rows unavailable: %s", exc)
        scan_by_sym = {}
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    kept, no_turnover, dropped_thin = [], 0, 0
    for r in rows:
        m = tile_metrics(scan_by_sym.get(r["symbol"]) or {})
        if m.get("avg_turnover") is None:
            m["avg_turnover"] = r.get("adv50")      # the closed frame's 50-bar close x volume
        if not passes_liquidity(m.get("avg_turnover"), min_tier):
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))
    pool_max = LIMIT_MAX * TAPE_POOL_MULT
    event_day = bool(today.get("event_day"))
    pool = kept[:pool_max]
    tiles = []
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r.get("ref_close"), "bands": [], "markers": [], "lines": [],
                      "badges": RES.tile_badges(r, active, event_day=event_day),
                      "stats": RES.tile_stats(r, event_day=event_day),
                      "why": RES.why_text(r),
                      "resiliency": r["resiliency"], "res_filter": dict(r["res_filter"]),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i)})
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts = {**counts, "no_turnover": no_turnover,
              "dropped_thin": dropped_thin - no_turnover + int(meta["dropped_thin"]),
              "shown": len(out)}
    if out:
        note = RES.note_text()
    elif active and not filters.get("shown"):
        note = RES.filter_empty_note(active, mode)
    else:
        note = RES.EMPTY_NOTE
    pm_state = (pm or {}).get("state") if pm is not None else None
    return {"tiles": out, "sort_unavailable": sort_unavailable or meta.get("sort_unavailable"),
            "matched": len(kept),
            "note": note,
            "res_sort": served, "res_sorts": res_sorts,
            "resiliency_board": RES.ready_block(counts, entry=entry, now=now_et, sort=served,
                                                filters=filters, today=today,
                                                pm_state=pm_state)}


def fallen_pool(entry: dict, *, sort: str, depth: int, min_tier: str) -> tuple:
    """The 📉 page's selection, before any tile is built: `fallen_tab.rank` at
    `depth` in the asked `sort`, then the liquidity floor (the resiliency
    pattern) on a COPY of the stored scan-row metrics; no scan row -> the
    closed frame's 50-bar close x volume, the same formula (the 🏔️ ATH
    pattern).

    Returns `(kept, counts, dropped_thin, no_turnover)`; `kept` is a list of
    `(row, metrics)` in page order, rows being the memo's own dicts —
    READ-ONLY. Extracted 2026-11-12 so the 📅 Long Term weekly read takes the
    exact pool `fallen_tiles` serves (one engine); `fallen_tiles` output is
    byte-identical.
    """
    from chart_maps import fallen_tab as FAL

    rows, counts = FAL.rank(entry, sort=sort, depth=depth)
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    kept, no_turnover, dropped_thin = [], 0, 0
    for r in rows:
        m = dict(r.get("metrics") or {})
        if m.get("avg_turnover") is None:
            m["avg_turnover"] = r.get("adv50")
        if not passes_liquidity(m.get("avg_turnover"), min_tier):
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))
    return kept, counts, dropped_thin, no_turnover


def fallen_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                 universe: str = "full", themes_first: bool = False,
                 sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                 ctx: Optional[dict] = None, now: Optional[datetime] = None,
                 depth: Optional[str] = None) -> dict:
    """📉 Down 40%+ — names far under their 52-week high, with Bonde's pick
    legs and 💥 what may have hit them.

    Ajay 2026-10-02: *"Can you build me a tab in chart maps about stocks that
    dropped more than 40% lowers from like app loving company as an example
    whcih si 60% low. But I also need you to capture informations about sales
    like Bondes and other indicators based on Bondes formula please."* then
    *"Scan the universe and bring me these stocks"* and *"also add things like
    possible catalyst that made is drop like that."*

    The whole read (closed bars, the 52-week high, Bonde's legs, the 💥 drop
    days) is memoised in `chart_maps.fallen_tab` by a background thread; this
    filters it to the asked depth, orders it, applies the liquidity floor,
    cuts to `limit + BAR_BUFFER` and makes ONE `_bulk_snaps` over that pool
    (handed to `board()` through `ctx`) plus ONE `zone_store.load_latest` for
    the 🏎️ Dual Momentum zone read. No scan parse, no universe snapshot, no
    Mongo read over the universe on the request path. Memo rows are never
    mutated: every tile is built from a deep copy of the pool rows only.

    UNMEASURED and display only — a distance and a count, not a signal.
    """
    import copy
    from chart_maps import dual_momentum_tab as DMT
    from chart_maps import fallen_tab as FAL
    from supply_demand import enterable as EN

    now_et = (now or datetime.now(ET)).astimezone(ET)
    d = FAL.parse_depth(depth)
    got = FAL.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": FAL.WARMING_NOTE,
                "fallen_board": FAL.warming_block(now=now_et, sort=sort, depth=d)}
    if got["state"] == "error":
        return {"tiles": [], "note": FAL.error_note(got.get("reason")),
                "fallen_board": FAL.error_block(got.get("reason"), now=now_et, sort=sort,
                                                depth=d)}
    entry = got["entry"]                                    # READ-ONLY (the memo's)
    kept, counts, dropped_thin, no_turnover = fallen_pool(entry, sort=sort, depth=d,
                                                          min_tier=min_tier)
    # every row at the depth (pre-floor), for the 📋 pick-coverage line only —
    # `fallen_pool` keeps the 2026-11-12 spec's 4-tuple; rank is deterministic.
    rows, _ = FAL.rank(entry, sort=sort, depth=d)

    # 2 — the pool, deep-copied, and the tile skeletons
    pool = [(copy.deepcopy(r), m) for r, m in kept[:limit + BAR_BUFFER]]
    tiles = []
    by_sym: dict = {}
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        cap = r.get("market_cap")
        marker = FAL.tile_marker(r)
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r["close"], "bars": [], "bands": [], "lines": [],
                      "markers": [marker] if marker else [],
                      "badges": FAL.tile_badges(r) + ([{"text": f"{_usd_short(cap)} cap",
                                                        "tone": "muted"}] if cap else []),
                      "stats": FAL.tile_stats(r),
                      "pick": copy.deepcopy(r.get("pick") or {"legs": {}}),
                      "fallen": FAL.tile_block(r),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i)})
        by_sym[sym] = r

    # 3 — ONE snapshot over the pool, ONE zone read, the 🏎️ DM zone block
    syms = [t["symbol"] for t in tiles]
    raw = _bulk_snaps(syms)
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("fallen_tiles: zone_store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    live = _live_from_snaps(tiles, raw)
    attach_enterable(tiles, kind=EN.KIND_DEMAND, live=live, docs=docs)
    for t in tiles:
        sym = t["symbol"]
        doc = docs.get(sym) or {}
        snap = (live or {}).get(sym) or {}
        prev = _f(snap.get("prev_day_close"))
        if prev is None:
            prev = _f(doc.get("prev_close"))
        zone = DMT.zone_read(_explosive_px(t), doc, t.get("enterable"), prev_close=prev)
        dem = zone.get("demand")
        if isinstance(dem, dict):
            t["bands"].append({"kind": "demand", "lo": float(dem["lo"]),
                               "hi": float(dem["hi"]), "label": "demand",
                               **LP.pad_fields(dem)})
            room = zone.get("room") or {}
            if _num(room.get("target_lo")) is not None and _num(room.get("target_hi")) is not None:
                t["bands"].append({"kind": "supply", "lo": float(room["target_lo"]),
                                   "hi": float(room["target_hi"]), "label": "first lid"})
            t["_bars"] = {"days": _zone_window(_stored_band(doc, dem), days)}
        t["badges"].append(DMT.zone_badge(zone, _dist_badge))
        t["stats"].extend(DMT.zone_stats(zone))
        t["why"] = FAL.why_text(by_sym[sym], DMT.zone_text(zone))
        t["fallen"]["zone"] = zone

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = by_sym[t["symbol"]].get("name") or _name_for(t["symbol"])
    counts.update(no_turnover=no_turnover,
                  dropped_thin=dropped_thin - no_turnover + int(meta["dropped_thin"]),
                  shown=len(out))
    tier_label = {"deep": f"Deep · ≥${int(LIQ_DEEP_USD / 1e6)}M/day",
                  "ok": f"Tradeable · ≥${int(LIQ_OK_USD / 1e6)}M/day",
                  "thin": f"Thin · ≥${int(LIQ_THIN_USD / 1e6)}M/day",
                  "any": "no floor"}.get(min_tier, min_tier)
    return {"tiles": out, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": len(kept),
            "note": FAL.NOTE if out else FAL.EMPTY_NOTE_FMT.format(depth=d),
            "scan_generated_at": entry.get("scan_generated_at"),
            "fallen_board": FAL.ready_block(counts, entry=entry, sort=sort, depth=d,
                                            min_tier_label=tier_label,
                                            rows=rows,
                                            stale_scan=bool(got.get("stale_scan")))}


def _usd_short(v) -> str:
    """$1.5B / $281M. Whole units — a dollar-volume figure carrying cents is
    false precision on a number that moves by millions between prints."""
    n = _num(v)
    if n is None:
        return "—"
    if n >= 1e9:
        return f"${n / 1e9:.1f}B"
    if n >= 1e6:
        return f"${n / 1e6:.0f}M"
    return f"${n / 1e3:.0f}K"

# Bonde sales tiers that clear the falling-knife gate on the Deep Demand and
# Gabbar boards (Ajay 2026-08-25: "both need pradeep bonde's sales and revenus
# quarter logic ... so we are not catching falling knives"). The tier names and
# the 5% floor behind "steady" are sepa/sales.py's — Bonde's own documented
# floor ("Sales/revenue should be up 5% or more.", 2007), contract-locked there.
# This tuple only SELECTS tiers;
# it must never redefine a threshold.
from sepa.sales import BONDE_PASS_TIERS  # one definition — sepa/sales.py



def drop10_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                 universe: str = "full", themes_first: bool = False,
                 sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                 ctx: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    """🔻 Down 10%+ today — stocks whose session low sits 10% or more under the
    prior close, still down or reclaimed.

    Ajay 2026-10-03: *"I would like to know about stocks that falled intraday
    more than 10% new tab please."*

    The whole read (the prior closes, the universe snapshot, the 💥 one-day
    catalysts) is memoised in `chart_maps.drop10_tab` by a background thread;
    this orders it, applies the liquidity floor, cuts to `limit + BAR_BUFFER`
    and makes ONE `_bulk_snaps` over that pool (handed to `board()` through
    `ctx`) plus ONE `zone_store.load_latest` for the demand zone read (the 📉
    shape). Memo rows are never mutated: every tile is built from a deep copy.

    UNMEASURED and display only — a distance, not a signal.
    """
    import copy
    from chart_maps import drop10_tab as D10
    from chart_maps import dual_momentum_tab as DMT
    from supply_demand import enterable as EN

    now_et = (now or datetime.now(ET)).astimezone(ET)
    got = D10.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": D10.WARMING_NOTE,
                "drop10_board": D10.warming_block(now=now_et, sort=sort)}
    if got["state"] == "error":
        return {"tiles": [], "note": D10.error_note(got.get("reason")),
                "drop10_board": D10.error_block(got.get("reason"), now=now_et, sort=sort)}
    entry = got["entry"]                                    # READ-ONLY (the memo's)
    rows, counts = D10.rank(entry, sort=sort)

    # 1 — the liquidity floor on the 50 closed sessions before this one
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    kept, no_turnover, dropped_thin = [], 0, 0
    for r in rows:
        m = {"avg_turnover": r.get("adv50"), "liquidity_tier": liquidity_tier(r.get("adv50"))}
        if not passes_liquidity(m.get("avg_turnover"), min_tier):
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))

    # 2 — the pool, deep-copied, and the tile skeletons
    pool = [(copy.deepcopy(r), m) for r, m in kept[:limit + BAR_BUFFER]]
    tiles = []
    by_sym: dict = {}
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r["last"], "bars": [], "bands": [], "lines": [],
                      "markers": [D10.tile_marker(r)],
                      "badges": D10.tile_badges(r),
                      "stats": D10.tile_stats(r),
                      "drop10": D10.tile_block(r),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i)})
        by_sym[sym] = r

    # 3 — ONE snapshot over the pool, ONE zone read, the 🏎️ DM zone block
    syms = [t["symbol"] for t in tiles]
    raw = _bulk_snaps(syms)
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("drop10_tiles: zone_store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    live = _live_from_snaps(tiles, raw)
    attach_enterable(tiles, kind=EN.KIND_DEMAND, live=live, docs=docs)
    for t in tiles:
        sym = t["symbol"]
        doc = docs.get(sym) or {}
        zone = DMT.zone_read(_explosive_px(t), doc, t.get("enterable"),
                             prev_close=by_sym[sym].get("prev_close"))
        dem = zone.get("demand")
        if isinstance(dem, dict):
            t["bands"].append({"kind": "demand", "lo": float(dem["lo"]),
                               "hi": float(dem["hi"]), "label": "demand",
                               **LP.pad_fields(dem)})
            room = zone.get("room") or {}
            if _num(room.get("target_lo")) is not None and _num(room.get("target_hi")) is not None:
                t["bands"].append({"kind": "supply", "lo": float(room["target_lo"]),
                                   "hi": float(room["target_hi"]), "label": "first lid"})
            t["_bars"] = {"days": _zone_window(_stored_band(doc, dem), days)}
        t["badges"].append(DMT.zone_badge(zone, _dist_badge))
        t["stats"].extend(DMT.zone_stats(zone))
        t["why"] = D10.why_text(by_sym[sym], DMT.zone_text(zone))
        t["drop10"]["zone"] = zone

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = by_sym[t["symbol"]].get("name") or _name_for(t["symbol"])
    counts.update(no_turnover=no_turnover,
                  dropped_thin=dropped_thin - no_turnover + int(meta["dropped_thin"]),
                  shown=len(out))
    tier_label = {"deep": f"Deep · ≥${int(LIQ_DEEP_USD / 1e6)}M/day",
                  "ok": f"Tradeable · ≥${int(LIQ_OK_USD / 1e6)}M/day",
                  "thin": f"Thin · ≥${int(LIQ_THIN_USD / 1e6)}M/day",
                  "any": "no floor"}.get(min_tier, min_tier)
    return {"tiles": out, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": len(kept),
            "note": D10.NOTE if out else D10.EMPTY_NOTE,
            "drop10_board": D10.ready_block(counts, entry=entry, sort=sort,
                                            min_tier_label=tier_label,
                                            stale=bool(got.get("stale")))}

def high_beta_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                    universe: str = "full", themes_first: bool = False,
                    sort: str = DEFAULT_SORT, min_tier: Optional[str] = None, *,
                    ctx: Optional[dict] = None, now: Optional[datetime] = None,
                    hb_filters: Optional[str] = None, hb_mode: Optional[str] = None,
                    hb_all: bool = False, hb_dir: Optional[str] = None) -> dict:
    """🎢 High Beta — every High-Beta stock of the full universe ∪ the
    Nasdaq-100 in his three categories, with today's move.

    Ajay 2026-10-14: *"Can you create a new tab for High Beta stocks"* and
    *"in the High Beta tab.I wanna able to sort my most volatile stocks"*.

    The whole read (β, σ, categories, today's move) is memoised in
    `chart_maps.high_beta_tab` by a background thread (the 🔻 shape). This
    orders it, applies the red-only view (`hb_all` lists every name), the
    ticked boxes and the liquidity floor; `rows` carries a compact row for
    EVERY name left, the charts are the first `limit + BAR_BUFFER` of them
    (ONE `_bulk_snaps` + ONE `zone_store.load_latest`). Memo rows are never
    mutated: every tile is built from a deep copy.

    2026-10-14 b — header sorts. Ajay 2026-10-14: *"Can you add sort function
    on the headers and also 5 day and 21 days columns ..."*. `sort` is any
    `HB.TAB_SORTS` key (one per sortable column) and `hb_dir` its direction
    ("asc" | "desc"; None / junk = the column's own first direction, resolved
    by `HB.resolve_dir`). `HB.rank` orders every row; the charts are the top of
    that SAME order (tiles keep the rank order through `_score`), so the cards
    follow the header the reader tapped.

    UNMEASURED and display only — an order, not a signal.
    """
    min_tier = min_tier or default_min_tier("high_beta")  # the tab opens with no floor (Ajay 2026-10-14)
    import copy
    from chart_maps import dual_momentum_tab as DMT
    from chart_maps import high_beta_tab as HB
    from supply_demand import enterable as EN

    now_et = (now or datetime.now(ET)).astimezone(ET)
    green = hb_all is True
    got = HB.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "rows": [], "warming": True, "note": HB.WARMING_NOTE,
                "high_beta_board": HB.warming_block(now=now_et, sort=sort, include_green=green,
                                                    direction=hb_dir)}
    if got["state"] == "error":
        return {"tiles": [], "rows": [], "note": HB.error_note(got.get("reason")),
                "high_beta_board": HB.error_block(got.get("reason"), now=now_et, sort=sort,
                                                  include_green=green, direction=hb_dir)}
    entry = got["entry"]                                    # READ-ONLY (the memo's)
    active = HB.parse_filters(hb_filters)
    mode = HB.parse_mode(hb_mode)
    rows, counts, filters = HB.rank(entry, sort=sort, direction=hb_dir, active=active,
                                    mode=mode, include_green=green)

    # 1 — the liquidity floor on the 50 closed sessions before this one. It
    # cuts the CHART pool only: `rows` keeps EVERY name in the view (A1 / his
    # K2 "every red name"), a name under the floor flagged `thin`.
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    qqq_ok = HB.qqq_available(entry)
    kept, compact, no_turnover, dropped_thin = [], [], 0, 0
    for r in rows:
        m = {"avg_turnover": r.get("adv50"), "liquidity_tier": liquidity_tier(r.get("adv50"))}
        # `thin` on the row = under the HOUSE floor (DEFAULT_MIN_TIER, absolute, informational);
        # `cut` = under the ACTIVE floor (no chart). Since 2026-10-14 the tab opens with "any",
        # so nothing is cut by default and a thin name is charted AND still flagged.
        thin = not passes_liquidity(m.get("avg_turnover"), DEFAULT_MIN_TIER)
        cut = not passes_liquidity(m.get("avg_turnover"), min_tier)
        compact.append(HB.compact_row(r, qqq_available=qqq_ok, thin=thin))
        if cut:
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))

    # 2 — the pool, deep-copied, and the tile skeletons
    pool = [(copy.deepcopy(r), m) for r, m in kept[:limit + BAR_BUFFER]]
    tiles = []
    by_sym: dict = {}
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": HB.last_print(r), "bars": [], "bands": [], "lines": [],
                      "markers": [],
                      "badges": HB.tile_badges(r, active),
                      "stats": HB.tile_stats(r),
                      "high_beta": HB.tile_block(r, qqq_available=qqq_ok),
                      "hb_filter": dict(r.get("hb_filter") or {}),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i)})
        by_sym[sym] = r

    # 3 — ONE snapshot over the pool, ONE zone read, the 🏎️ DM zone block
    syms = [t["symbol"] for t in tiles]
    raw = _bulk_snaps(syms) if syms else {}
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms) if syms else (None, {})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("high_beta_tiles: zone_store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    live = _live_from_snaps(tiles, raw)
    attach_enterable(tiles, kind=EN.KIND_DEMAND, live=live, docs=docs)
    for t in tiles:
        sym = t["symbol"]
        doc = docs.get(sym) or {}
        zone = DMT.zone_read(_explosive_px(t), doc, t.get("enterable"),
                             prev_close=by_sym[sym].get("prev_close"))
        dem = zone.get("demand")
        if isinstance(dem, dict):
            t["bands"].append({"kind": "demand", "lo": float(dem["lo"]),
                               "hi": float(dem["hi"]), "label": "demand",
                               **LP.pad_fields(dem)})
            room = zone.get("room") or {}
            if _num(room.get("target_lo")) is not None and _num(room.get("target_hi")) is not None:
                t["bands"].append({"kind": "supply", "lo": float(room["target_lo"]),
                                   "hi": float(room["target_hi"]), "label": "first lid"})
            t["_bars"] = {"days": _zone_window(_stored_band(doc, dem), days)}
        t["badges"].append(DMT.zone_badge(zone, _dist_badge))
        t["stats"].extend(DMT.zone_stats(zone))
        t["why"] = HB.why_text(by_sym[sym], DMT.zone_text(zone))
        t["high_beta"]["zone"] = zone

    out, meta = (_finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
                 if tiles else ([], {"dropped_thin": 0, "sort_unavailable": None}))
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts.update(no_turnover=no_turnover,
                  dropped_thin=dropped_thin - no_turnover + int(meta.get("dropped_thin") or 0),
                  shown=len(out), rows=len(compact))
    tier_label = {"deep": f"Deep · ≥${int(LIQ_DEEP_USD / 1e6)}M/day",
                  "ok": f"Tradeable · ≥${int(LIQ_OK_USD / 1e6)}M/day",
                  "thin": f"Thin · ≥${int(LIQ_THIN_USD / 1e6)}M/day",
                  "any": "no floor"}.get(min_tier, min_tier)
    if out:
        note = HB.note_text()
    elif int((entry.get("counts") or {}).get("listed") or 0) == 0:
        note = HB.EMPTY_NOTE
    else:
        note = HB.EMPTY_VIEW_NOTE
    return {"tiles": out, "rows": compact, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": len(kept), "note": note,
            "high_beta_board": HB.ready_block(counts, entry=entry, sort=sort,
                                              min_tier_label=tier_label, filters=filters,
                                              include_green=green,
                                              stale=bool(got.get("stale")), charts=len(out),
                                              direction=hb_dir)}


def high_beta_watch(*, now: Optional[datetime] = None) -> dict:
    """The 🎢 tape-burst watch list, served over HTTP to the cron process
    (`GET /chart-maps/high-beta/watch`). Read off the tab's memo ONLY: a cold
    memo answers `warming` (the ONE warm thread starts server-side; a second
    GET while it runs starts nothing). Every listed name, red and green,
    biggest drop first, above the house $2 share-price floor
    (`trading.safety_floor.MIN_SHARE_PRICE`) — NO cap (the kind owns its cap)."""
    from chart_maps import high_beta_tab as HB
    from trading.safety_floor import MIN_SHARE_PRICE
    now_et = (now or datetime.now(ET)).astimezone(ET)
    got = HB.cached_or_warm("full", now=now_et)
    if got["state"] != "ready":
        return {"state": got["state"], "warming": got["state"] == "warming",
                "reason": got.get("reason"), "as_of": None, "symbols": []}
    entry = got["entry"]
    rows, _counts, _filters = HB.rank(entry, sort=HB.SORT_DROP, active=(), include_green=True)
    syms, under = [], 0
    for r in rows:
        px = HB.last_print(r)
        if px is None or px < MIN_SHARE_PRICE:
            under += 1
            continue
        td = r.get("today") or {}
        syms.append({"symbol": r["symbol"], "beta": r.get("beta"),
                     "cats": list(r.get("cats") or []), "move_pct": td.get("move_pct"),
                     "state": td.get("state")})
    return {"state": "ready", "warming": False, "reason": None,
            "session": entry.get("session"), "mode": entry.get("mode"),
            "as_of": entry.get("as_of"), "built_at": entry.get("built_at"),
            "stale": bool(got.get("stale")), "price_floor": MIN_SHARE_PRICE,
            "n_listed": len(rows), "n_under_floor": under, "symbols": syms}


def _tier_label(min_tier: str) -> str:
    """The served floor words — the exact mapping `fallen_tiles` inlines (the three
    inline copies stay; folding them is out of scope, BUILD_SPEC6 §3.8.1)."""
    return {"deep": f"Deep · ≥${int(LIQ_DEEP_USD / 1e6)}M/day",
            "ok": f"Tradeable · ≥${int(LIQ_OK_USD / 1e6)}M/day",
            "thin": f"Thin · ≥${int(LIQ_THIN_USD / 1e6)}M/day",
            "any": "no floor"}.get(min_tier, min_tier)


def doji_sweep_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                     universe: str = "full", themes_first: bool = False,
                     sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                     ctx: Optional[dict] = None, now: Optional[datetime] = None,
                     dj: Optional[str] = None, dj_body: Optional[str] = None) -> dict:
    """🕯️ Doji Sweep — a doji whose low tested the prior 20-session low, in a
    downtrend (2026-10-16).

    Ajay 2026-10-16: *"create me a new tab for Doji candle after a sweep. For any
    stocks after a down trend. May be from all chart maps especially on the 60%
    70% down stocks"* — then *"Within 5% either side counts as a test"* and
    *"Yes, any read; chips narrow"*.

    The whole read (closed daily candles, the doji, the test of the prior low,
    the three downtrend reads) is memoised in `chart_maps.doji_sweep_tab` by a
    background thread over ONE cached-frames find; this applies the body switch
    (`dj_body`, 5 default / 10) and the chips (`dj`, every ticked chip must
    pass), orders it (`doji_sweep_tab.rank`), applies the liquidity floor on the
    row's 50-bar turnover, cuts to `limit + BAR_BUFFER` and makes ONE
    `_bulk_snaps` over that pool (handed to `board()` through `ctx`, the shared
    live now-line) plus ONE `zone_store.load_latest` for the 🏎️ zone read. Memo
    rows are never mutated: every tile is built from a deep copy.

    UNMEASURED until `doji_sweep_measured` carries the pre-registered study.
    Display only — WRITES NOTHING (the 17:20 `patterns.history` run records the
    fired candles in its own ledger bucket); nothing here gates a scan, pushes a
    phone, sizes a position or enters a lane.
    """
    import copy
    from chart_maps import doji_sweep_tab as DJ
    from chart_maps import dual_momentum_tab as DMT
    from supply_demand import enterable as EN

    now_et = (now or datetime.now(ET)).astimezone(ET)
    body = DJ.parse_body(dj_body)
    active = DJ.parse_filters(dj)
    got = DJ.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": DJ.WARMING_NOTE,
                "doji_sweep_board": DJ.warming_block(now=now_et, sort=sort, body=body,
                                                     active=active)}
    if got["state"] == "error":
        reason = got.get("reason")
        return {"tiles": [], "note": DJ.error_note(reason),
                "doji_sweep_board": DJ.error_block(reason, now=now_et, sort=sort, body=body,
                                                   active=active)}
    entry = got["entry"]                                    # READ-ONLY (the memo's)
    rows, counts, filters = DJ.rank(entry, sort=sort, active=active, body=body)

    # 1 — the liquidity floor first, on the row's own 50-bar close x volume (no
    # scan row on this tab)
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    kept, no_turnover, dropped_thin = [], 0, 0
    for r in rows:
        m = {"avg_turnover": r.get("adv50")}
        if not passes_liquidity(m.get("avg_turnover"), min_tier):
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))

    # 2 — the pool, deep-copied, and the tile skeletons
    pool = [(copy.deepcopy(r), m) for r, m in kept[:limit + BAR_BUFFER]]
    tiles = []
    by_sym: dict = {}
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r["close"], "bars": [], "bands": [],
                      "lines": DJ.tile_lines(r), "markers": DJ.tile_markers(r),
                      "badges": DJ.tile_badges(r), "stats": DJ.tile_stats(r),
                      "doji_sweep": DJ.tile_block(r),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i)})
        by_sym[sym] = r

    # 3 — ONE snapshot over the pool, ONE zone read, the 🏎️ DM zone block
    syms = [t["symbol"] for t in tiles]
    raw = _bulk_snaps(syms)
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(syms)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("doji_sweep_tiles: zone_store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    live = _live_from_snaps(tiles, raw)
    attach_enterable(tiles, kind=EN.KIND_DEMAND, live=live, docs=docs)
    for t in tiles:
        sym = t["symbol"]
        doc = docs.get(sym) or {}
        snap = (live or {}).get(sym) or {}
        prev = _f(snap.get("prev_day_close"))
        if prev is None:
            prev = _f(doc.get("prev_close"))
        zone = DMT.zone_read(_explosive_px(t), doc, t.get("enterable"), prev_close=prev)
        dem = zone.get("demand")
        if isinstance(dem, dict):
            t["bands"].append({"kind": "demand", "lo": float(dem["lo"]),
                               "hi": float(dem["hi"]), "label": "demand",
                               **LP.pad_fields(dem)})
            room = zone.get("room") or {}
            if _num(room.get("target_lo")) is not None and _num(room.get("target_hi")) is not None:
                t["bands"].append({"kind": "supply", "lo": float(room["target_lo"]),
                                   "hi": float(room["target_hi"]), "label": "first lid"})
            t["_bars"] = {"days": _zone_window(_stored_band(doc, dem), days)}
        t["badges"].append(DMT.zone_badge(zone, _dist_badge))
        t["stats"].extend(DMT.zone_stats(zone))
        t["why"] = DJ.why_text(by_sym[sym], DMT.zone_text(zone))
        t["doji_sweep"]["zone"] = zone

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier=min_tier, snaps=raw)
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts.update(no_turnover=no_turnover,
                  dropped_thin=dropped_thin - no_turnover + int(meta["dropped_thin"]),
                  shown=len(out))
    return {"tiles": out, "sort_unavailable": meta.get("sort_unavailable"),
            "matched": len(kept),
            "note": DJ.NOTE if out else DJ.EMPTY_NOTE,
            "doji_sweep_board": DJ.ready_block(counts, entry=entry, sort=sort, body=body,
                                               filters=filters,
                                               min_tier_label=_tier_label(min_tier))}


def _bonde_gate(snap: Optional[dict]) -> tuple[str, Optional[dict]]:
    """("pass"|"fail"|"unknown", sales_block) for one symbol's sales snapshot."""
    sales = (snap or {}).get("sales") or None
    if not sales or sales.get("score") is None:
        return "unknown", sales
    return ("pass" if sales.get("tier") in BONDE_PASS_TIERS else "fail"), sales


def _sales_badge(sales: dict) -> dict:
    g = _f(sales.get("growth_yoy_pct"))
    accel = " · accelerating" if sales.get("accelerating") else ""
    return {"text": f"🟢 Sales {sales.get('tier')} {g:+.0f}%{accel}" if g is not None
            else f"🟢 Sales {sales.get('tier')}", "tone": "good"}


def _gex_decor(tiles: list, wall_kind: str) -> Optional[str]:
    """🧲 dealer-gamma chips on shown tiles (Ajay 2026-08-27: "add the gex
    chips to the demand zone tabs"). Decoration only, applied AFTER _finish
    so ranking never depends on it, and only over the shown slice (~24
    symbols — the topping-tab model).

    The verdict is gex_history.board_bucket — the SAME pure read the GEX
    Board page buckets with, so the two surfaces can never disagree:
    bullish → dips get bought (good for a zone entry), bearish → moves get
    amplified (the knife warning), mixed → NO badge: only a verdict earns
    pixels. Coverage is the nightly ~200-name snapshot universe, so most
    full-universe tiles legitimately carry nothing.

    Wall confluence is the demand-zone-specific read: the put wall sitting
    ON the drawn demand band (call wall on a supply lid) means dealer
    hedging defends the same shelf the chart found — flagged within
    _GEX_WALL_PCT of the band edges.

    Rows are POST-CLOSE snapshots; returns the newest date_et seen so the
    payload can say whose close the chips describe. Never raises."""
    try:
        from options import gex_history as GH
        snaps = GH.snapshot_for([t.get("symbol") for t in tiles])
        if not snaps:
            return None
        as_of = None
        for t in tiles:
            row = snaps.get(t.get("symbol"))
            if not row:
                continue
            as_of = max(as_of or "", row.get("date_et") or "")
            bucket = GH.board_bucket(row)
            if bucket == "bullish":
                t.setdefault("badges", []).append(
                    {"text": "🧲 Gamma helps — dips get bought", "tone": "good"})
            elif bucket == "bearish":
                t.setdefault("badges", []).append(
                    {"text": "🧲 Gamma hurts — moves amplified", "tone": "warn"})
            wall = _f(row.get("put_wall" if wall_kind == "demand" else "call_wall"))
            if wall is None:
                continue
            for b in t.get("bands") or []:
                if b.get("kind") != wall_kind:
                    continue
                lo, hi = _f(b.get("lo")), _f(b.get("hi"))
                if lo is None or hi is None:
                    continue
                if lo * (1 - _GEX_WALL_PCT / 100) <= wall <= hi * (1 + _GEX_WALL_PCT / 100):
                    t.setdefault("badges", []).append(
                        {"text": (f"🛡️ Put wall ${wall:g} at zone"
                                  if wall_kind == "demand"
                                  else f"🧱 Call wall ${wall:g} at lid"),
                         "tone": "good"})
                    break
        return as_of or None
    except Exception as exc:                       # decoration never breaks a board
        log.warning("chart-maps: gex decor failed: %s", exc)
        return None


# Wall-on-band tolerance, % beyond the band edges. 2% mirrors CLUSTER_PCT's
# "same level seen twice" scale in chart_maps/support.py.
_GEX_WALL_PCT = 2.0


def _flow_badge(inflow: Optional[dict]) -> Optional[dict]:
    """The Deep Demand flow verdict as one badge, for any board whose rows
    carry it (Ajay 2026-08-25: "bake in CMF flow logic in to this one too").
    Neutral and missing render NOTHING — only a verdict earns pixels."""
    f = inflow or {}
    cmf = _f(f.get("cmf_20"))
    if f.get("state") == "inflow":
        return {"text": (f"💰 Money flowing in — CMF {cmf:+.2f}"
                         if cmf is not None else "💰 Money flowing in"),
                "tone": "good"}
    if f.get("state") == "distribution":
        return {"text": (f"🔻 Still distributing — CMF {cmf:+.2f}"
                         if cmf is not None else "🔻 Still distributing"),
                "tone": "warn"}
    return None


def deep_demand_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                      universe: str = "full",
                      themes_first: bool = THEMES_FIRST_DEFAULT,
                      sort: str = DEFAULT_SORT,
                      min_tier: str = DEFAULT_MIN_TIER,
                      phase: str = "reached",
                      min_room: Optional[float] = None,
                      levels: str = "all") -> dict:
    """Deep Demand: broke the FIRST demand band, entering the SECOND — and
    Bonde sales say the business didn't break with the price.

    Ajay 2026-08-25: "stocks entering second level of demand zone from the top
    but sales are intact ... penalized stocks that actually have good revenue
    but market does not realize it."

    Price half comes from the demand scan's `deep_rows` (computed in-scan
    because these names usually fail trend_ok and never reach `rows` —
    supply_demand/deep_demand.py). Sales half joins the weekly research cache
    at read time. The gate here is STRICT both ways: failing Bonde's floor
    excludes, and UNKNOWN sales also exclude — this board's whole claim is
    "the revenue is intact", which cannot be said about a name with no data.
    Both exclusion counts ride on the payload; a thin board explains itself.

    `levels` (2026-09-16, Ajay: "can you do level 4 and give me filters for
    that") narrows the board to one or more ARRIVAL levels — "all" (default)
    or a comma list, "3,4". Parsed in ONE place, `deep_demand.parse_levels`,
    which FAILS OPEN: a garbage spec serves the full board, never an empty
    one. The filter runs AFTER the Bonde gate, the reversed-already drop and
    the room floor, so `level_counts` — computed with the filter OFF — says
    how many names sit at each level under the current phase/room/sales
    settings. It is a filter, never a rank: the order stays proximity-first.
    """
    from supply_demand import demand_reentry as D
    from supply_demand import deep_demand as DD
    # Every position sentence on this tile, with the basis of every number
    # said out loud (2026-09-17). PURE — strings in, strings out.
    from supply_demand import deep_demand_wording as DW
    from sepa import research

    data = D.cached_or_warm(universe, limit=LIMIT_MAX)
    if data.get("warming"):
        return {"tiles": [], "warming": True,
                "universe_key": data.get("universe_key") or universe,
                "progress": data.get("progress"),
                "note": "scanning for deeper demand-level arrivals…"}

    rows = data.get("deep_rows") or []
    # The toggle (Ajay 2026-08-31). deep_demand.read already classifies every
    # row "in" (inside its arrival band) vs "near" (falling toward it within
    # NEAR_PCT), and the old board mixed the two. The toggle splits along that
    # existing line: reached = in, approaching = near. A filter, not a new
    # predicate — nothing about what qualifies changed.
    want_state = "near" if phase == "approaching" else "in"
    rows = [r for r in rows
            if ((r.get("deep_demand") or {}).get("state") == want_state)]
    live_rows = _live_rows([r.get("symbol") for r in rows])   # fetched ONCE, reused
    live = _live_last([r.get("symbol") for r in rows], live_rows)
    rows, dropped_bounced = drop_bounced(
        rows, lambda r: _num(((r.get("deep_demand") or {}).get("second_band") or {}).get("hi")),
        live)
    # The room floor (Ajay 2026-09-05: "the same logic in Demand and deep
    # demand zone"). Room is read to the first unbroken band overhead — for a
    # deep row that is usually its BROKEN first band, drawn on the tile as
    # the lid — from the live print, the second band excluded as the entry.
    rows, hidden_low_room, rooms = drop_low_room(rows, live, min_room)
    # Closest to the second band first on the LIVE print, flow inside a 0.5%
    # bucket (Ajay 2026-09-03) — the same key the scan sorted with
    # (deep_demand.sort_key -> demand_order.deep_key), re-read at the live
    # price. Supersedes the 2026-08-26 CMF-first weighted score.
    rows = rerank_live(rows, _order.deep_key, live)
    snaps = research.sales_snapshot([r.get("symbol") for r in rows if r.get("symbol")])
    flash_syms = _flash_symbols()

    # The per-level filter (Ajay 2026-09-16). ONE parser, and it fails open —
    # `parse_levels` returns None for "all", for an empty spec and for
    # anything it cannot read, so a stale bookmark shows the whole board
    # rather than an empty tab that reads as "nothing qualifies today".
    levels_sel = DD.parse_levels(levels)
    # How many names sit at each level with the level filter OFF — so the
    # chips do not go to zero the moment one of them is ticked. Keys are
    # derived from DD.LEVEL_CHOICES (2..MAX_LEVELS_BROKEN+1), never typed, so
    # widening the cap adds a chip on its own.
    #
    # Counted inside the loop, after the Bonde gate, the room floor and the
    # already-reversed drop, AND behind the same liquidity floor `_finish`
    # applies — otherwise the chip counts thin names the board then drops and
    # overstates its own page (2026-09-16 review). It does NOT subtract the
    # `limit` cut: the number is "names at this level on this board", and the
    # page shows the first `limit` of them. Every surface that prints it says
    # exactly that.
    level_counts = {str(n): 0 for n in DD.LEVEL_CHOICES}
    hidden_by_level = 0

    tiles, dropped_weak, dropped_unknown = [], 0, 0
    for rank, r in enumerate(rows):
        sym = (r.get("symbol") or "").upper()
        d = r.get("deep_demand") or {}
        if not sym or not d:
            continue
        state, sales = _bonde_gate(snaps.get(sym))
        if state == "fail":
            dropped_weak += 1
            continue
        if state == "unknown":
            dropped_unknown += 1
            continue

        top, second = d.get("top_band") or {}, d.get("second_band") or {}
        # Every level this name has ALREADY CROSSED, high->low (Ajay
        # 2026-09-16: "the stocks that crosses the first level of support and
        # lying in second or third level of support"). `second_band` keeps its
        # name across demand_order / room_floor / rules_info but now MEANS the
        # band price arrived at — the 2nd, the 3rd or the 4th.
        # Back-compat: a row cached before this change carries only
        # `top_band`, so it renders as the single broken level it always did.
        broken = [b for b in (d.get("broken_bands")
                              or ([top] if top else [])) if isinstance(b, dict)]
        lv_broken = int(_num(d.get("levels_broken")) or len(broken) or 1)
        level = int(_num(d.get("level")) or (lv_broken + 1))
        # Count FIRST, filter SECOND — the chip labels must not be computed
        # off an already-filtered list, or ticking "4" would zero the "2" and
        # "3" chips that are the only way back. A level outside LEVEL_CHOICES
        # (a row cached under a wider cap) is counted nowhere but still
        # filtered, so no chip ever claims it.
        if str(level) in level_counts and passes_liquidity(
                (tile_metrics(r) or {}).get("avg_turnover"), min_tier):
            level_counts[str(level)] += 1
        if levels_sel is not None and level not in levels_sel:
            hidden_by_level += 1
            continue
        bands = []
        s_lo, s_hi = _num(second.get("lo")), _num(second.get("hi"))
        px_live = _live_px(r, live)
        # Which way it got here TODAY (2026-09-08): falling into / bouncing off
        # the SECOND band — the entry this board is about. Read first (review
        # 2026-09-14, D5) because a RECLAIM from below changes the band label
        # and the chip: 'approaching from the top' must not dress a name that
        # closed under the band yesterday. deep_demand.read carries the same
        # flag off the scan's prev_close; the live read wins when it exists.
        ap_badge = _approach_badge(
            sym, {"lo": s_lo, "hi": s_hi} if s_lo is not None else None, live_rows, live)
        reclaiming = bool(d.get("reclaiming")) or (
            ap_badge is not None and ap_badge.get("_dir") == "reclaiming")
        # Every crossed level is drawn (Ajay 2026-09-16, on a Deep Demand
        # screenshot: "there are two level of support in this chart and the
        # price is at the second level of support"). Walked LOW->HIGH so each
        # band is clamped against the band UNDER it — the arrival band for the
        # lowest crossed level, the next crossed level up after that — then
        # emitted HIGH->LOW, the way the tile reads.
        #
        # A 1-touch band is a single swing low widened ±1.75% into a box
        # (price_zones._make_zone), and on 4/100 tiles that box straddled the
        # band below it — red painted over the green entry band (2026-09-14,
        # TRU/PLD/EME/KHC). Say what it is, and never let it cover the band
        # under it. Generalised from the single-band clamp on 2026-09-16: with
        # N crossed levels a fully swallowed band is DROPPED, never inverted.
        # `ref` always walks on the band's ORIGINAL top, never the clamped lo.
        broken_geo = [(_num(b.get("lo")), _num(b.get("hi"))) for b in broken]
        drawn: list = []
        ref = s_hi
        for b, (b_lo, b_hi) in zip(reversed(broken), reversed(broken_geo)):
            if b_lo is None or b_hi is None:
                drawn.append(None)
                continue
            lo_draw = b_lo
            if ref is not None and lo_draw <= ref:
                lo_draw = round(ref + 0.01, 2)
            b_touch = _num(b.get("touches"))
            one_touch = b_touch is not None and b_touch < 2     # unknown ≠ 1-touch
            drawn.append({"lo": lo_draw, "hi": b_hi, "one_touch": one_touch}
                         if b_hi > lo_draw else None)
            ref = b_hi
        for i, dr in enumerate(reversed(drawn)):                # back to high->low
            if dr is None:
                continue
            label = f"{DD.ordinal(i + 1)} demand · broken"
            bands.append({"kind": "supply", "lo": dr["lo"], "hi": dr["hi"],
                          "label": f"{label} (1-touch swing)" if dr["one_touch"] else label})
        # The distance the RANK, room and gate used — the live print when the
        # tape has one, else the scan's (review 2026-09-14, D3). Read HERE,
        # above the band label, because the label, the badge and the why line
        # must all describe the SAME print: the band was labelled "reclaiming"
        # off yesterday's close while the live print sat 5.24% clear of it
        # (APLD, 2026-09-17).
        dist = _disp_dist(r, live, d, "second_band")
        if s_lo is not None:
            bands.append({"kind": "demand", "lo": s_lo, "hi": s_hi,
                          "label": DW.band_label(level, dist, reclaiming, phase),
                          **LP.pad_fields(second)})
        # The lids price meets FIRST overhead, as the zones tiles draw them
        # (review 2026-09-14, D2): the TARGET line used to land on a band the
        # deep tile never drew. Deduped against EVERY crossed band, on its
        # ORIGINAL (pre-clamp) geometry — a clamped lo would miss the match.
        for lid in _lids_above(r.get("supply_zones") or [], px_live):
            if any(b_lo is not None and b_hi is not None
                   and abs(lid["lo"] - b_lo) < 0.011 and abs(lid["hi"] - b_hi) < 0.011
                   for b_lo, b_hi in broken_geo):
                continue
            bands.append({"kind": "supply", "lo": lid["lo"], "hi": lid["hi"], "label": "supply"})

        lines = []
        plan = r.get("plan") or {}
        # The plan must belong to the band this tile draws. `_pick_entry_zone`
        # admits a band up to 1.5% ABOVE price, so on a 'near' row it can
        # build BUY/STOP/TARGET on the BROKEN first band — BUY drawn inside
        # the red box, STOP under it, and on TXNM a TARGET below the STOP
        # (2026-09-14, 4/100 rows). Draw the plan only when it is the second
        # band's plan and its geometry is a trade.
        p_lo = _num(plan.get("entry_low"))
        p_stop, p_tgt = _num(plan.get("stop")), _num(plan.get("target"))
        plan_is_ours = (p_lo is None or s_lo is None or abs(p_lo - s_lo) < 0.011)
        plan_is_sane = (p_stop is None or p_tgt is None or p_tgt > p_stop)
        if plan_is_ours and plan_is_sane:
            for key, label, tone in (("entry_ref", "BUY", "buy"),
                                     ("stop", "STOP", "stop"),
                                     ("target", "TARGET", "target")):
                pv = _num(plan.get(key))
                if pv is not None:
                    lines.append({"price": pv, "label": label, "tone": tone})

        g = _f((sales or {}).get("growth_yoy_pct"))
        below = _f(d.get("below_top_pct"))
        # EVERY NUMBER NAMES ITS PRINT (2026-09-17). `dist` is measured on the
        # LIVE print; `below` and `reclaiming` are measured on the SCAN close.
        # Side by side and unlabelled they read as a contradiction: APLD's
        # tile called one band "0.8% under" (closed print) and "5.24% above"
        # (live print) in the same breath, and badged "Reclaiming" a band the
        # tape had already left. His call, after seeing the numbers — "Ok it
        # should be ok to be there. but I know its not 5% band thats ok.." —
        # so the name STAYS: `BOUNCE_DONE_PCT` is untouched, nothing about who
        # qualifies moves, and ONLY the words change. Every sentence is built
        # in supply_demand/deep_demand_wording.py, which guards each clause on
        # its own inputs — a missing field renders shorter, never raises.
        # The LIVE map, not `_live_px` — that helper falls back to the scan's
        # `last_price`, so asking it would call every tile "live" on a day the
        # tape is unreachable, which is the lie in miniature.
        dist_basis = (DW.LIVE_BASIS if (live or {}).get(sym) is not None
                      else DW.SCAN_BASIS)
        # `reclaiming` is a PRIOR-CLOSE fact either way it arrives: the scan
        # flag needs `prev_close` (deep_demand.py:363) and the live approach
        # read is computed off the prior bar. Without one of the two behind
        # it the clause is dropped, never asserted.
        prev_close_known = bool(d.get("reclaiming")) or ap_badge is not None
        why = DW.why_sentence(levels_broken=lv_broken, level=level,
                              below_top_pct=below, dist_pct=dist,
                              reclaiming=reclaiming,
                              prev_close_known=prev_close_known,
                              dist_basis=dist_basis, sales_growth_pct=g)

        badges = [{"text": DW.badge_text(level, dist, reclaiming),
                   "tone": "warn"}]
        if ap_badge:
            badges.insert(0, {"text": ap_badge["text"], "tone": ap_badge["tone"]})
            why = f"{why} — {ap_badge['_text']}"
        # The flow verdict (Ajay 2026-08-25: "bullish momentum stocks and
        # inflow signals"). States and numbers come from sepa/volume via
        # deep_demand.inflow_read — never re-derived here.
        flow = _order.inflow_of(r) or {}
        f_state = flow.get("state")
        f_cmf = _f(flow.get("cmf_20"))
        if f_state == "inflow":
            badges.append({"text": (f"💰 Money flowing in — CMF {f_cmf:+.2f} · "
                                     f"{flow.get('accum_days_25', 0)}↑/"
                                     f"{flow.get('dist_days_25', 0)}↓ days"
                                     if f_cmf is not None else "💰 Money flowing in"),
                           "tone": "good"})
        elif f_state == "distribution":
            badges.append({"text": (f"🔻 Still distributing — CMF {f_cmf:+.2f}"
                                     if f_cmf is not None else "🔻 Still distributing"),
                           "tone": "warn"})
        if flow.get("pocket_pivot"):
            badges.append({"text": "⚡ Pocket pivot", "tone": "good"})
        if sales:
            badges.append(_sales_badge(sales))
        if not r.get("trend_ok", True):
            badges.append({"text": "⚠ Trend gate failed — that's the premise",
                           "tone": "muted"})
        if sym in flash_syms:
            badges.append({"text": "⚡ Tape burst at zone", "tone": "good"})

        liq = r.get("liquidity") or {}
        stats = [{"k": "Sales YoY", "v": f"{g:+.0f}%" if g is not None else "—"},
                 {"k": "Flow", "v": (f"CMF {f_cmf:+.2f}" if f_cmf is not None else "—")},
                 {"k": "Vol days", "v": (f"{flow.get('accum_days_25')}↑ / "
                                          f"{flow.get('dist_days_25')}↓"
                                          if flow.get("accum_days_25") is not None else "—")},
                 {"k": "Liquidity", "v": (liq.get("tier") or "—")},
                 _room_stat_row(rooms, sym)]

        # The score IS the position in the live re-rank above (`_finish`
        # ranks `_score` DESCENDING): inside the band, then nearest, flow
        # and CMF inside a 0.5% bucket. Sales growth no longer ranks — it
        # GATES (Bonde) and is said on the badge. Replaced the 2026-08-26
        # weighted flow/CMF/in-band/sales score on 2026-09-03.
        tiles.append({
            "symbol": sym,
            "name": r.get("name") or _name_for(sym),
            "href": _href(sym, "supply"),
            "bars": [],
            # Sized to the OLDEST defining swing on the screen — the arrival
            # band OR any crossed level above it. The slim dict used to drop
            # `oldest_touch_bars`, so every deep tile was 130 bars and 56/100
            # drew a band whose touches were all off-screen (2026-09-14); with
            # 2 crossed levels (2026-09-16) the 1st one can be 200 bars back,
            # so the max runs over all of them. `_zone_window` still clamps at
            # ZONE_BARS_MAX.
            "_bars": {"days": max([_zone_window(second, days)]
                                  + [_zone_window(b, days) for b in broken])
                      if second else _zone_window(None, days)},
            "bands": bands,
            # How many demand levels this name has already crossed (2026-09-16).
            # Flat, so it reaches the FE. NOT a stats row: the board is dense
            # and the badge already says which level it is standing in.
            "levels_broken": lv_broken,
            # WHICH PRINT the position sentence was measured on, and the
            # number it quoted (2026-09-17). DESCRIPTIVE ONLY — these three
            # order nothing, gate nothing and hide nothing; they exist so the
            # FE and a test can check that the words match the state without
            # re-deriving it. `left_band` is NOT a membership read: the drop
            # tolerance is still `BOUNCE_DONE_PCT` (7.0) on `drop_bounced`.
            "print_basis": dist_basis,
            "dist_pct": _num(dist),
            "left_band": _num(dist) is not None and _num(dist) > 0,
            "lines": lines,
            "markers": [],
            "stats": stats,
            "why": why,
            "theme": _theme(sym),
            # Falling-knife flag for _knife_decor (2026-09-09). Absent on a row
            # that never computed it -> False -> no badge, never a wrong one.
            "_knife": bool(r.get("is_knife")),
            "_sweep": ((r.get("sweep") or {}).get("state")),
            "badges": badges,
            "_score": float(len(rows) - rank),
            "_m": tile_metrics(r),
        })

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    gex_as_of = _gex_decor(out, "demand")
    _dwell_decor(out)
    _knife_decor(out)
    _sweep_decor(out)
    attach_heat(out)
    _heat_decor(out)
    flow_counts = {"inflow": 0, "neutral": 0, "distribution": 0}
    for t in tiles:
        st = next((b for b in t.get("badges") or [] if "Money flowing in" in b["text"]), None)
        if st:
            flow_counts["inflow"] += 1
        elif any("Still distributing" in b["text"] for b in t.get("badges") or []):
            flow_counts["distribution"] += 1
        else:
            flow_counts["neutral"] += 1
    # Depth is NOT an edge until a study says so. The adjacent claim (a second
    # band under the print catches the name) measured `no_signal` on 24,994
    # episodes — docs/supply_demand/band_structure.md, 2026-09-16 — so nothing
    # here may read as one. `deep_levels_measured` is WP-D's output module; it
    # is absent, or carries MEASURED = None, until the replay has run.
    try:
        from supply_demand import deep_levels_measured as DLM
    except ImportError:
        DLM = None
    from supply_demand import price_zones as _pz
    # DELEGATE — never read MEASURED["status"] here. `note()` fails closed:
    # pending, no_signal and an unquotable `separates` all return the same
    # honest sentence, and only a quotable separating run says otherwise. A
    # raw status read put "Depth is measured: pending." on this board.
    _note_fn = getattr(DLM, "note", None) if DLM is not None else None
    depth_note = (f" {_note_fn()}" if callable(_note_fn)
                  else " Depth is NOT measured yet — levels order nothing "
                       "and gate nothing.")
    # One clause, and ONLY when he has narrowed it — an "all" board must read
    # exactly as it did before the filter existed. Ordinals come from
    # DD.ordinal, never a typed "4th".
    levels_note = ""
    if levels_sel is not None:
        _picked = " / ".join(DD.ordinal(n) for n in sorted(levels_sel))
        levels_note = (f" Showing {_picked} level arrivals only — "
                       f"{hidden_by_level} hidden by the level filter.")
    # WHICH PRINT the position numbers on this page were taken on
    # (2026-09-17). Counted over the tiles actually SERVED, so the sentence
    # describes the page in front of him. Descriptive only — it orders
    # nothing, gates nothing and drops nothing.
    _live_n = sum(1 for t in out if t.get("print_basis") == DW.LIVE_BASIS)
    position_basis = {"live": _live_n, "scan": len(out) - _live_n,
                      "note": DW.basis_note(
                          DW.LIVE_BASIS if _live_n else DW.SCAN_BASIS,
                          _live_n, len(out))}
    basis_note = f" {position_basis['note']}" if position_basis["note"] else ""
    return {"tiles": out, **meta,
            "position_basis": position_basis,
            # The per-level filter (Ajay 2026-09-16). `levels` echoes the
            # NORMALISED selection, so a garbage spec comes back as "all" and
            # the chips render the state the board actually served.
            "levels": DD.levels_label(levels_sel),
            "level_counts": level_counts,
            "hidden_by_level": hidden_by_level,
            "phase": ("approaching" if phase == "approaching" else "reached"),
            "matched": len(rows),
            "gex_as_of": gex_as_of,
            "flow_counts": flow_counts,
            "dropped_weak_sales": dropped_weak,
            "dropped_bounced": dropped_bounced, "bounce_done_pct": BOUNCE_DONE_PCT,
            **_room_meta(min_room, hidden_low_room),
            "dropped_no_sales_data": dropped_unknown,
            "deep_n": data.get("deep_n"),
            "universe_key": data.get("universe_key"),
            "universe_label": data.get("universe_label"),
            "universe_choices": data.get("universe_choices"),
            "scanned": data.get("scanned"),
            "note": (f"Names that crossed one or more demand bands and are arriving at the "
                     f"next level down (up to the {DD.ordinal(DD.MAX_LEVELS_BROKEN + 1)}). "
                     f"Levels are counted among the {_pz.MAX_ZONES_PER_SIDE} bands nearest "
                     f"the print, not the whole stack — a name can have older bands above "
                     f"those. Kept only when Bonde sales tiers (steady/strong/explosive, "
                     f"his 5% YoY floor) say the business is intact. This scan: "
                     f"{len(rows)} arrivals, {dropped_weak} dropped for weak/declining "
                     f"sales, {dropped_unknown} dropped for no sales data. Money flow "
                     f"(CMF-20 + up/down volume days, Minervini p.71-76 counts): "
                     f"{flow_counts['inflow']} flowing in · {flow_counts['neutral']} neutral · "
                     f"{flow_counts['distribution']} still distributing. Order: "
                     f"{'nearest their arrival band first' if phase == 'approaching' else 'inside their arrival band first'}"
                     f" on the live print, money flow (CMF) ranking within a 0.5% "
                     f"distance bucket; names already {BOUNCE_DONE_PCT:.0f}% off the band "
                     f"are dropped, and so are names with under "
                     f"{_room_meta(min_room, 0)['min_room']:g}% of room to the first band "
                     f"overhead on the live print ({hidden_low_room} hidden). These fail the "
                     f"trend gate BY DESIGN — size and stop accordingly."
                     f"{levels_note}{basis_note}{depth_note}"),
            "generated_at": data.get("as_of")}


def _verdict_badges(kind: str, v: dict) -> list:
    """The one badge for a turning-bullish tile, gated like every other study.

    `group` is what lets `chartOverlays.filterTile` drop the SENTENCE along
    with the band and the line when he unticks the family. It is carried even
    on these two tabs, where the family is the whole point, because the tile
    shape must be identical everywhere — a badge without a group would survive
    a filter that removes its own drawing, and the chart would then show a
    verdict for an overlay that is not on the screen.
    """
    from supply_demand import turning_bullish as TB
    text, tone = TB.verdict_text(kind, v)
    return [{"text": text, "tone": tone, "group": kind}] if text else []


def _amd_read(v: dict, px) -> Optional[dict]:
    """The AMD cycle as the four numbers Ajay reads: where the manipulation
    bottomed, how far price is off it, and how far it is from turning into
    distribution.

    TWO BOTTOMS, kept apart on purpose. `raid_price` is the LOW that actually
    printed during the raid — the bottom of the manipulation leg. `raid_level`
    is the base edge that was swept to get there. They are different prices
    (on 2026-09-17 one stored row read raid_price 902.60 against raid_level
    918.88, a 1.8% difference), and collapsing them would put an entry level
    1.8% away from where he meant it.

    `distribution_level` is the base top: the cycle turns to distribution when
    a close clears it (supply_demand/amd.py's `opp` edge), so the distance to
    it is literally "how close is this to being distributed".

    Distances are from the tile's CLOSED scan print, the same print every other
    read on these tiles keys on (board.py's 2026-09-15 note). None wherever an
    input is missing — never a zero standing in for an unknown.
    """
    if not isinstance(v, dict):
        return None
    low = _num(v.get("raid_price"))
    edge = _num(v.get("raid_level"))
    top = _num(v.get("base_hi"))
    px = _num(px)
    def _pct(frm, to):
        if frm is None or to is None or not frm:
            return None
        return round((to - frm) / frm * 100.0, 2)
    return {
        "grade": v.get("grade"),
        "phase": v.get("phase"),
        "raid_low": low,                       # the bottom of the manipulation
        "raid_level": edge,                    # the base edge that was swept
        "raid_depth_pct": _num(v.get("raid_depth_pct")),
        "raid_vol_ratio": _num(v.get("raid_vol_ratio")),
        "raid_bars_ago": v.get("raid_bars_ago"),
        "raid_date": v.get("raid_date"),
        "distribution_level": top,             # a close above this = distribution
        "base_lo": _num(v.get("base_lo")),
        "base_bars": v.get("base_bars"),
        # Signed: positive = price is ABOVE the manipulation bottom.
        "above_raid_low_pct": _pct(low, px) if (low and px) else None,
        # Positive = distribution is still overhead; negative = price is
        # already through it and the cycle has resolved.
        "to_distribution_pct": _pct(px, top) if (px and top) else None,
    }


# The AMD cycle IN FLIGHT (Ajay 2026-09-17: "Today its not granular we do not
# show potentially or in the flight mani pulation i wanna see those").
#
# The stored detector only fires on a COMPLETE raid: price traded through the
# base low AND closed back inside. Until that close a sweep happening right now
# is invisible — measured 2026-09-17 at 15:2x ET, 156 names had already swept
# their base low and traded back inside with the bar still open, and 172 were
# below the edge unresolved. APH read `basing` on the board while its day low
# (77.08) sat under its base floor (77.70) and price was back at 78.01.
#
# NOT ONE THRESHOLD IS PICKED HERE. Each state is a fact about today's own low
# and the live print against the stored base edge:
#   sweeping   the live print is BELOW the edge — the sweep is happening
#   reclaimed  today's low pierced the edge and price is back inside
#   holding    today's low never reached the edge
# "How close is close" is NOT bucketed: `to_edge_pct` is served as a number so
# he sorts and filters it himself rather than inheriting a distance nobody gave.
AMD_FLIGHT_STATES = ("sweeping", "reclaimed", "holding")

# How deep into the sorted document the live state filter searches. The whole
# sweep is ~2,700 names and one bulk quote call covers them, so this is a
# ceiling against a runaway document rather than a sample.
TB_FLIGHT_SCAN_LIMIT = 4000

# The FOURTH served value of `state` (2026-09-21) — deliberately NOT a member of
# AMD_FLIGHT_STATES: the chip row and `parse_flight` iterate that tuple, so
# "unknown" is never a chip and never a selectable filter. It is what the read
# says when the inputs for `reclaimed` vs `holding` do not exist yet.
AMD_FLIGHT_UNKNOWN = "unknown"

# WHY a name can be priced and still have no state (Ajay 2026-09-21, the AMD tab
# in pre-market: "These chips are not working" — 43 names read `reclaimed` and 0
# read `holding`). Before the first regular-session print the day aggregate is
# all zeros (ANAB 09:30:09 ET: low 0, close 0, last trade 56.00) and `0 < base_lo`
# is true for every name, so every one of them read "today's low pierced the
# edge". The other pre-session shape is the phantom echo `prices._drop_phantom_tail`
# documents: the previous session's completed aggregate re-stamped with today's
# date, whose low is a REAL number — belonging to a session that is over.
#
# The sentence is built ONCE, here, and served; the frontend prints it and
# composes nothing. It says neither "bounce" nor "reversal", and it makes no
# claim about the clock — the zero aggregate outlives 09:30 by seconds.
NO_SESSION_LOW_REASON = (
    "no session low yet — the day aggregate is zero, or still echoes the prior "
    "session, until the first regular-session prints (pre-market, and the first "
    "seconds after 09:30 ET); reclaimed vs holding needs a low that does not "
    "exist. Sweeping is read from the live print alone."
)

# What the whole-grade-set count costs, MEASURED — never estimated.
# Re-runnable: backend/scripts/snapshot_cost_probe.py (print the dict, paste it
# here, and state the environment in the doc). Re-run before quoting it.
FLIGHT_COST_MEASURED = {
    "date": "2026-09-21",
    "n_default": 422,
    "s_default": 0.651,
    "n_all": 2681,
    "s_all": 3.879,
}

FLIGHT_COST_NOTE = (
    "Counts are over every name at the selected grades — the same set a chip "
    "click searches — from one live quote call per request (measured "
    "{date}: {n_default} names \u2248 {s_default:g} s, the full {n_all}-name "
    "sweep \u2248 {s_all:g} s)."
).format(**FLIGHT_COST_MEASURED)


def _amd_flight(v: dict, snap: dict, *,
                low_session: Optional[str] = None) -> Optional[dict]:
    """The live, UNCONFIRMED half of the AMD cycle for one name.

    `v` is the stored verdict (for `base_lo`), `snap` a RAW `bulk_snapshot` row
    (a `bulk_live_prices` row also works — it keeps every field read here).
    None when nothing at all is known: no base edge, or no usable print.

    Everything here is provisional by construction: the bar has not closed, so
    a `reclaimed` name is a raid FORMING, not a raid. The served `confirmed`
    flag is always False for exactly that reason, and the surface says so.

    A SESSION low exists only when the aggregate holds a positive low AND the
    row's own print stamp says that low belongs to this session. Without one the
    state is `AMD_FLIGHT_UNKNOWN` with `reason` set — never a state guessed off
    a zero or off the prior session's echo. `low_session` is the session date
    the board is reading (`_session_day`), passed in so this stays pure.
    """
    if not isinstance(v, dict) or not isinstance(snap, dict):
        return None
    lo = _f(v.get("base_lo"))
    px = _f(snap.get("last_trade_price"))
    if px is None:
        px = _f(snap.get("price"))
    if px is None:
        px = _f(snap.get("close"))
    if lo is None or px is None or lo <= 0 or px <= 0:
        return None
    raw_low = _f(snap.get("low"))
    from sepa import prices as _p
    # None on a row with no stamped, priced trade (the test fixtures and any
    # feed row without lastTrade); {price, epoch, date, session} on a live one.
    ep = _p.extended_print(snap)
    has_low = raw_low is not None and raw_low > 0
    if has_low and ep is not None:
        # A pre-market print, or a print dated off the session being read, is
        # the echo shape: the low on the row is the PRIOR session's.
        if (ep.get("session") == "premarket"
                or (low_session is not None and ep.get("date") != low_session)):
            has_low = False
    if px < lo:
        state = "sweeping"
    elif not has_low:
        state = AMD_FLIGHT_UNKNOWN
    elif raw_low < lo:
        state = "reclaimed"
    else:
        state = "holding"
    return {
        "state": state,
        "confirmed": False,          # the bar has not closed. Never True here.
        "base_lo": lo,
        "day_low": raw_low if has_low else None,
        "price": px,
        # Signed distance from the live print to the base edge. Positive =
        # above it. A NUMBER, not a bucket: he picks what "close" means.
        "to_edge_pct": round((px - lo) / px * 100.0, 2),
        # How far under the edge today's low actually went, when it did.
        "pierce_pct": (round((lo - raw_low) / lo * 100.0, 2)
                       if has_low and raw_low < lo else None),
        "swept_today": (True if state == "sweeping"
                        else ((raw_low < lo) if has_low else None)),
        "above_edge": px >= lo,
        "low_session": low_session if has_low else None,
        "print_session": ep.get("session") if ep else None,
        "print_date": ep.get("date") if ep else None,
        "reason": (None if (has_low or state == "sweeping")
                   else NO_SESSION_LOW_REASON),
    }


def _flight_scope(counted: int, flight_by_sym: dict, flight_counts: dict,
                  grades: list) -> dict:
    """WHAT the live flight read covered and what it could not answer.

    Ajay 2026-09-21: the chips read "43 / Reclaimed · 0 / Holding" in pre-market
    and there was nothing on the surface saying the numbers were unknowable
    rather than measured. Every sentence the page prints about that is built
    here, from the counts themselves — the frontend composes none of it.
    """
    blocks = list(flight_by_sym.values())
    priced = len(blocks)
    no_session_low = int(flight_counts.get(AMD_FLIGHT_UNKNOWN) or 0)
    sessions = [f.get("low_session") for f in blocks if f.get("low_session")]
    any_low = bool(sessions)
    unknowable = ([st for st in AMD_FLIGHT_STATES if st != "sweeping"]
                  if priced and not any_low else [])
    if priced == 0 and counted > 0:
        reason = "no live quotes came back"
    elif no_session_low > 0:
        reason = NO_SESSION_LOW_REASON
    else:
        reason = None
    reason_line = (
        "%d of %d priced names have %s" % (no_session_low, priced,
                                           NO_SESSION_LOW_REASON)
        if no_session_low > 0 else None)
    return {
        "counted": counted,
        "priced": priced,
        "no_print": max(0, counted - priced),
        "no_session_low": no_session_low,
        "low_session": sessions[0] if any_low else None,
        "unknowable": unknowable,
        "reason": reason,
        "reason_line": reason_line,
        "grades": list(grades or []),
        "note": FLIGHT_COST_NOTE,
    }


def parse_flight(spec) -> Optional[frozenset]:
    """A `flight=` spec -> which live states to keep, or None for all.

    Fails OPEN like every other spec parser on these boards: junk or an unknown
    state returns None and the caller gets the unfiltered board rather than an
    empty page.
    """
    if spec is None:
        return None
    if isinstance(spec, str):
        raw = [p.strip().lower() for p in spec.replace("+", ",").split(",")]
    else:
        try:
            raw = [str(p).strip().lower() for p in spec]
        except TypeError:
            return None
    if any(p == "all" for p in raw):
        return None
    keep = frozenset(p for p in raw if p in AMD_FLIGHT_STATES)
    return keep or None


def turning_bullish_tiles(kind: str, limit: int = LIMIT_DEFAULT,
                          days: int = BARS_DEFAULT,
                          themes_first: bool = THEMES_FIRST_DEFAULT,
                          min_tier: str = DEFAULT_MIN_TIER,
                          sort: str = DEFAULT_SORT,
                          grades=None, flight=None, *,
                          ctx: Optional[dict] = None) -> dict:
    """Two tabs — Keltner coils and AMD raids (Ajay 2026-09-13).

    *"I need two tabs in chart maps for me to look at where stocks are bullish
    in the recent 6 months where they are turning bullish"*.

    Both read the SAME modules the chart overlays draw from
    (`supply_demand/keltner.py`, `supply_demand/amd.py`) through
    `supply_demand/turning_bullish.py`, so a name on the board and the same
    name's chart can never disagree about its state.

    Reads the cron's stored document — never scans on the request path. The
    sweep is cheap (2,669 names in 11s, measured 2026-09-13) but it still loads a 500-bar
    frame per symbol, and doing that while he waits is how a tab times out at
    the open.

    NEITHER STUDY IS CITED AND NEITHER GATES ANYTHING. `keltner.CITED` and
    `amd.CITED` are both False; the app measured AMD's nearest relative, the
    ICT tab, at +0.03R over 6,004 signals against placebo. Both boards print
    their own fire rate under them for the same reason.

    `ctx` (2026-09-21) is an out-of-band slot the CALLER owns: when given, this
    writes exactly one key, `ctx["snaps"]` — the raw `bulk_snapshot` map it
    already fetched — so `board()` can reuse it for the live now-line instead of
    fanning out a second time. It is NOT a payload key: raw rows carry pandas
    Timestamps and the payload must stay `json.dumps`-able without `default=`.
    """
    from supply_demand import turning_bullish as TB

    # THE LIVE FILTER RUNS BEFORE THE LIMIT. Asking TB.board for `limit` rows
    # and then filtering would search only the first 80 of 2,678 for names that
    # are sweeping right now — the cohort he is looking for is spread across
    # the whole document, not clustered at the top of its ordering.
    want_flight = parse_flight(flight) if kind == "amd" else None
    # ALWAYS the whole sweep on the AMD tab (2026-09-21), not only when a filter
    # is on: the chips promise "Counts are live" over the grade set, and counting
    # the page instead meant the number changed the moment he clicked it.
    # TB.board sorts THEN slices, so the unfiltered page is still pool[:limit] —
    # the same rows in the same order as asking for `limit` directly.
    b = TB.board(kind, limit=(TB_FLIGHT_SCAN_LIMIT if kind == "amd" else limit),
                 grades=grades)
    pool = b.get("rows") or []
    # ONE bulk snapshot per request. It feeds the flight read, every tile's
    # today-bar overlay (through `snap=` / `snaps=`), and — via `ctx` —
    # `board()`'s live now-line. RAW rows: `bulk_live_prices` drops `high` and
    # `date`, which `with_today_bar` needs.
    raw = _bulk_snaps([r.get("symbol") for r in pool])
    if ctx is not None:
        ctx["snaps"] = raw
    rows = pool
    flight_by_sym: dict = {}
    low_session = None
    counted = len(pool)
    if kind == "amd":
        try:
            low_session = _session_day().isoformat()
            for r in pool:
                sym = (r.get("symbol") or "").upper()
                fr = _amd_flight(r.get("amd") or {}, raw.get(sym) or {},
                                 low_session=low_session)
                if fr is not None:
                    flight_by_sym[r["symbol"]] = fr
        except Exception as exc:                                # noqa: BLE001
            log.debug("turning_bullish_tiles: live flight read failed: %s", exc)
    # ONE counting rule: a key counts the pool rows whose SERVED state equals it.
    # A row with no served block at all (no print, no base) is in no key — it
    # lives in `flight_scope.no_print` — so the keys always sum to `priced`.
    flight_counts = {st: sum(1 for f in flight_by_sym.values()
                             if f.get("state") == st)
                     for st in AMD_FLIGHT_STATES}
    flight_counts[AMD_FLIGHT_UNKNOWN] = sum(
        1 for f in flight_by_sym.values()
        if f.get("state") == AMD_FLIGHT_UNKNOWN)
    flight_scope = (_flight_scope(counted, flight_by_sym, flight_counts,
                                  b.get("grades") or [])
                    if kind == "amd" else None)
    if want_flight:
        # A name with NO live read is UNKNOWN, not "holding" — it is dropped
        # from a state-filtered board rather than filed under a state it was
        # never measured to be in.
        rows = [r for r in pool
                if (flight_by_sym.get(r.get("symbol")) or {}).get("state") in want_flight]
    rows = rows[:max(1, int(limit))]
    # Sortable tile numbers come from the SEPA scan row, same as every other
    # tab — `tile_metrics` takes a ROW, never a symbol. A name the scan has not
    # seen still gets a tile: it simply carries no metrics, rather than being
    # dropped from a board that is about chart structure, not liquidity.
    try:
        from sepa import scanner
        latest = scanner.load_latest() or {}
        scan_by_sym = {r.get("symbol"): r for r in (latest.get("all_results") or [])
                       if r.get("symbol")}
    except Exception as exc:                                # noqa: BLE001
        log.debug("turning_bullish_tiles: scan rows unavailable: %s", exc)
        scan_by_sym = {}
    tiles = []
    for r in rows:
        sym = r["symbol"]
        _frame: list = []
        bars = bars_for(sym, days, snap=_snap_for(raw, sym), frame_out=_frame)
        if not bars:
            continue
        v = r.get(kind) or {}
        bands, lines, markers = [], [], []
        if kind == "keltner":
            # NO FLAT LINES HERE (Ajay 2026-09-13, MU): the channel is an EMA
            # plus an ATR multiple, so it bends every bar. Three scalars drawn
            # across the tile would say the band sat at its LAST value for the
            # whole window, which is false everywhere except the right edge.
            # The curve is attached below, after the frame is loaded once.
            pass
        else:
            lo, hi = _num(v.get("base_lo")), _num(v.get("base_hi"))
            if lo is not None and hi is not None:
                bands.append({"kind": "amd_accumulation", "lo": lo, "hi": hi,
                              "label": "A — base (%s bars)" % (v.get("base_bars") or "?")})
            raid = _num(v.get("raid_price"))
            if raid is not None:
                from supply_demand import amd as _amd
                lines.append({"price": raid, "tone": "amd",
                              "label": _amd.raid_label(
                                  {"price": raid,
                                   "depth_pct": _num(v.get("raid_depth_pct")),
                                   "vol_ratio": _num(v.get("raid_vol_ratio"))})})
            # WHERE it happened (2026-09-14): the stored verdict carries the
            # bar dates, so the board marks the base start and the raid bar
            # without a second frame read. Same kinds as amd.chart_overlay.
            for key, mk, lab in (("base_date", "amd_a", "A"),
                                 ("raid_date", "amd_m", "M"),
                                 ("markup_date", "amd_d", "D"),
                                 ("failed_date", "amd_x", "✗")):
                if v.get(key):
                    markers.append({"date": str(v[key]), "kind": mk, "label": lab})
        tiles.append({
            "symbol": sym, "name": _name_for(sym), "theme": _theme(sym),
            "href": _href(sym), "bars": bars,
            "last_close": _num(r.get("last_close")),
            "bands": bands, "lines": lines, "markers": markers,
            # The verdict rides ON the tile so the board and the chart say the
            # same sentence about one name — literally the same helper, so the
            # tab's badge and the chart's badge are one string built once.
            "verdict": v,
            "badges": _verdict_badges(kind, v),
            # The numbers he actually trades this board on (Ajay 2026-09-17:
            # "I am rely on manipulation.. I wanna use that as an entry the
            # bottom of manipulation.. Feel free to bring stocks that are
            # getting distributed too"). Every one is a STORED field or a
            # distance from the tile's own scan print to one — nothing new is
            # computed and no threshold is invented here.
            "amd_read": (_amd_read(v, _num(r.get("last_close")))
                         if kind == "amd" else None),
            # The live, unconfirmed half — where this name is against its base
            # edge RIGHT NOW. None when no live print came back.
            "amd_flight": flight_by_sym.get(sym),
            # Minus ATTACH_OWNED_KEYS: a flat None there would make the 🧨 and
            # 🪜 attachers skip this tile (see `published_metrics`).
            **published_metrics(tile_metrics(scan_by_sym.get(sym) or {})),
            # The same numbers again under the private key `_finish` reads.
            # The flat spread above is the tile's published shape (minus the
            # attacher-owned keys); `_m` keeps every column and is popped before the payload leaves, so this adds nothing
            # to the wire and lets these two tabs use the ONE ranking engine
            # instead of a second sort written here.
            "_m": tile_metrics(scan_by_sym.get(sym) or {}),
        })
        if kind == "keltner":
            try:
                from sepa import prices
                _keltner_curves(tiles[-1],
                                _norm_frame(prices.load_prices(sym.upper())))
            except Exception as exc:                            # noqa: BLE001
                log.debug("turning_bullish_tiles: curve %s failed: %s", sym, exc)
        # The MAs reach these two tabs too — they are "our charts" as much as
        # any other tile board, and the frame `bars_for` already read comes
        # back in `_frame`, so this costs no extra load.
        if _frame:
            _ma_curves(tiles[-1], _frame[0])
            EO.attach(tiles[-1], _frame[0])     # EMA 21 / 50, own key (2026-12-28)

    # Both tabs ADVERTISED the sort dropdown and ignored it until 2026-09-15:
    # `board()` handed every other tab's ordering to `_finish` and these two
    # ranked by the stored row order alone. They go through the same engine now
    # — which is also what gives them the 🧨 read and its ordering.
    #
    # `min_tier="any"` is not a new setting, it is THIS BOARD'S EXISTING RULE
    # written in `_finish`'s vocabulary: the comment above the tile loop says a
    # name the scan has not seen still gets a tile, "rather than being dropped
    # from a board that is about chart structure, not liquidity". Handing
    # `_finish` a real floor would have quietly deleted every name the SEPA
    # scan has no row for, which is a different board than the one he asked
    # for. The `min_tier` argument stays accepted and unused, as it was.
    #
    # ONE ORDERING SIDE EFFECT, accepted 2026-09-15 (his call to change): these
    # two tabs used to apply `_theme_rank` alone, so `themes_first` only pulled
    # theme names to the front. `_finish` also applies `_spread` (MAX_PER_THEME,
    # default order only), so a 7th name of one theme now sits behind the other
    # themes instead of in front of them. It DROPS nothing — `_spread` keeps the
    # overflow as a tail — and it is the same spread every other tab already
    # shows; an explicit sort skips it entirely.
    # `test_turning_bullish_themes_first_SPREADS_but_drops_nothing` pins it.
    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier="any",
                        snaps=raw)

    n_rows = b.get("n_rows") or 0
    n_all = b.get("n_all") or 0
    pct = round(100.0 * n_all / n_rows, 1) if n_rows else None
    return {
        "tiles": out,
        "sort_unavailable": meta.get("sort_unavailable"),
        "matched": n_all,
        "scanned": b.get("n_scanned"),
        "priced": n_rows,
        "fire_pct": pct,
        "counts": b.get("counts") or {},
        # WHICH grades this payload is, every grade it COULD be, and how many
        # names sit at each — so the filter's choices come from the enforcing
        # tuple and the page can never present a filtered board as the whole
        # one (Ajay 2026-09-17: "I wanna see all AMD and also filterable AMD").
        "flight_counts": flight_counts,
        # WHAT the counts covered, which states are unknowable right now and
        # why — server-built text, so the page composes no sentence of its own.
        "flight_scope": flight_scope,
        "flight": sorted(want_flight) if want_flight else [],
        "flight_states": list(AMD_FLIGHT_STATES),
        "grades": b.get("grades") or [],
        "grades_all": b.get("grades_all") or [],
        "grade_counts": b.get("grade_counts") or {},
        "params": b.get("params") or {},
        "built_at": b.get("built_at"),
        "note": _turning_note(kind, n_all, n_rows, pct),
    }


def _turning_note(kind: str, n_all: int, n_rows: int, pct) -> str:
    """The sentence under the board.

    IT LEADS WITH THE MEASUREMENT, not with the mechanics. Both reads were
    measured against a placebo on 2026-09-13 and BOTH CAME BACK INVERTED on
    their own claim — not null, inverted — so a note that explained the setup
    first and mentioned the study last would be burying the only thing on the
    page that changes what he does with it. Scripts:
    `backend/scripts/turning_bullish_keltner_study.py` and
    `..._amd_study.py`, both re-runnable verbatim.

    Re-measured 2026-09-14 on the wide list (~3,700 names) with the AMD
    detector that can fail a cycle; both still inverted. The body leads with
    that run; 2026-09-13 values appear only as labelled comparisons.
    """
    where = ("%s of %s priced names (%s%%)"
             % (f"{n_all:,}", f"{n_rows:,}", pct if pct is not None else "?"))
    common = (" Uncited and display-only: nothing in the app gates, alerts or "
              "buys on either read. Re-run the study yourself — "
              "backend/scripts/turning_bullish_%s_study.py."
              % ("keltner" if kind == "keltner" else "amd"))
    if kind == "keltner":
        return (
            "RE-MEASURED 2026-09-14 ON 3,704 NAMES AND THE CLAIM IS STILL "
            "INVERTED — harder than on 2026-09-13. Over 1,662,135 closed daily "
            "bars a coiled bar returned LESS than every other bar of the same "
            "names: 21-day median lift −0.55pp (95% CI −0.72 to −0.37), 10d "
            "−0.30pp (−0.40 to −0.20), 5d −0.22pp (−0.27 to −0.17); win rate "
            "48.3% vs 50.7% at 5d. And a coiled name closes above its upper "
            "Keltner band within 21 sessions 38.6% of the time (CI 37.8–39.6) "
            "against 55.4% (54.9–55.9) for a name in the SAME upper half with "
            "the SAME rising 20-EMA and no squeeze — the squeeze makes that "
            "break 16.2pp LESS likely. Against that one-clause control the "
            "squeeze itself now subtracts (21d −0.25pp, CI −0.47 to −0.06). "
            "The 2026-09-13 positive cell — a coil of 21+ bars, +1.34pp on "
            "2,660 names — did not survive the wider list: +0.23pp (CI −0.44 "
            "to +0.88) over 752 names, a null. WHAT THE BOARD IS: the "
            "Bollinger band inside the Keltner channel (compression), price in "
            "the upper half, the 20-day midline rising. A squeeze is "
            "COMPRESSION, NOT A DIRECTION. Longest coil first as an ORDER, "
            "not a measured ranking. "
            + where + "." + common)
    return (
        "RE-MEASURED 2026-09-14 WITH THE FAILED PHASE, ON 3,712 NAMES, AND "
        "THE CLAIM IS STILL INVERTED — smaller than on 2026-09-13, not gone. "
        "The old detector never ended a cycle on a close through the raided "
        "edge and so kept counting bars in an already-broken base as raids — "
        "237,802 of them, as many as the real fires — which is where most of "
        "the −8.9pp came from. On 1,592,057 evaluated bars the state now "
        "fires on 15.1% of bars. Forward returns against every other bar of "
        "the same names: 5d −0.36% (95% CI −0.77 to −0.06), 10d −0.48% (−1.07 "
        "to −0.02), 21d −0.41% (−1.11 to +0.15). The one thing this read "
        "claims — a fresh raid precedes a close above the base top within 21 "
        "sessions — against a like-for-like bar sitting INSIDE its own live "
        "base at the same distance below the top: 51.9% vs 56.1%, −4.2pp (CI "
        "−6.9 to −1.9), negative in all seven distance buckets. This board's "
        "own cut (raid 0–3 sessions ago) is worse: 48.9% vs 54.4%, −5.6pp (CI "
        "−9.0 to −2.7). Raid recency separates nothing on returns (0–3 vs "
        "4–10: every CI spans zero), so the 3-session bound here is a "
        "BOARD-SIZE cut and not an accuracy gain — at 10 sessions this state "
        "carries 759 of 3,634 names. WHAT THE BOARD IS: the base low was "
        "swept and price CLOSED back inside it, so the stops under the base "
        "are gone and the markup through the top has not happened. A close "
        "BEYOND the edge would be a breakout and means the opposite thing; a "
        "close back THROUGH the raided edge ends the cycle as FAILED, and a "
        "base that re-forms after a failure reads as basing. Longest base "
        "first. " + where
        + ", so treat it as a description of the tape, not a screen." + common)


def topping_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                  themes_first: bool = THEMES_FIRST_DEFAULT,
                  sort: str = DEFAULT_SORT,
                  min_tier: str = DEFAULT_MIN_TIER) -> dict:
    """S3 Topping / short candidates — aggressive distribution, book-cited.

    Ajay 2026-08-25: "for shorting I need ones which recently got heavy
    institutional selling and in S3 topping stage. Our flow and distribution
    is occurring aggressively. Add any other indicators that are in the book."

    A pure SLICE of the SEPA scan file — every read below already exists on
    the row, each from a book-cited module (verified against the brain RAG,
    both books, 2026-08-25):

      * stage 3 "Topping" / 4 "Decline"        — sepa/stage.py, TLSW pp.73-76
      * more down days on above-avg volume     — sepa/volume.py, TLSW p.76
      * CMF outflow zone                       — sepa/volume.py thresholds
      * largest 1-day/1-week drop since Stage 2— sepa/sell_signals.py, TLSW p.90
      * below 50-day on heavy vol / below 200  — sell_signals; TLSW p.75,
                                                 TTLAC §6 (200-day break is
                                                 Minervini's own short trigger)
      * climax / churn / heavy-vol down day /
        high-vol reversal / exhaustion gap     — sepa/climax_distribution.py,
                                                 TTLAC §9 pp.186-188
      * late-stage base count (4th/5th)        — row.base_count, TLSW pp.81-82

    Gate: stage in (3, 4) AND at least TWO independent distribution
    evidences. Ranked by how aggressively the selling reads (evidence count,
    then climax + sell-signal severity, then RS weakness). Declining Bonde
    sales appear as a CONFIRMING badge only — fundamentals lag at tops.
    NOT an inverted buy list: nothing here is backtested, and the note says
    so out loud.
    """
    from sepa import scanner
    from sepa import research
    from sepa.volume import DIST_RATIO_THRESHOLD

    latest = scanner.load_latest()
    if not latest:
        return {"tiles": [], "note": "no scan yet — run a SEPA scan first"}
    rows = latest.get("all_results") or []
    sell_flash = _flash_sell_symbols()

    picked = []
    for r in rows:
        stg = r.get("stage") or {}
        if stg.get("stage") not in (3, 4):
            continue
        # No ETFs: the first live board surfaced LABD — a 3x INVERSE fund —
        # as a "short". Wrappers track baskets; stage/distribution reads on
        # them describe the basket, not an institutional exit.
        if r.get("is_etf"):
            continue
        vol = r.get("volume") or {}
        sell = r.get("sell_signals") or {}
        sig = sell.get("signals") or {}
        clim = r.get("climax_distribution") or {}
        tells = clim.get("tells") or {}

        evidence = []   # (badge_text, tone)
        dn, up = vol.get("dn_days_on_avg_vol"), vol.get("up_days_on_avg_vol")
        ratio = _f(vol.get("up_down_vol_ratio"))
        if (vol.get("accumulation_strength") == "distributing"
                or (ratio is not None and ratio <= DIST_RATIO_THRESHOLD)):
            evidence.append((f"📉 {dn}↓ vs {up}↑ days on above-avg volume", "warn"))
        cmf = _f(vol.get("cmf_20"))
        if vol.get("cmf_signal") == "outflow":
            evidence.append((f"🔻 Outflow — CMF {cmf:+.2f}" if cmf is not None
                             else "🔻 Outflow", "warn"))
        dd, ad = vol.get("distribution_days_25") or 0, vol.get("accumulation_days_25") or 0
        if dd - ad >= 3:
            evidence.append((f"📉 {dd} distribution vs {ad} accumulation days", "warn"))
        if sig.get("largest_1d_decline_since_stage2") or sig.get("largest_1w_decline_since_stage2"):
            span = "1-day" if sig.get("largest_1d_decline_since_stage2") else "1-week"
            evidence.append((f"💥 Largest {span} drop since the Stage 2 advance", "warn"))
        if sig.get("close_below_50ma_on_high_vol"):
            evidence.append(("⬇ Closed below the 50-day on heavy volume", "warn"))
        if sig.get("close_below_200ma"):
            evidence.append(("⬇ Below the 200-day — Minervini's own short trigger", "warn"))
        if r.get("distribution_selling"):
            why_d = (r.get("distribution_reason") or "selling into strength")
            evidence.append((f"🏦 {why_d}", "warn"))
        if clim.get("in_climax") or sig.get("climax_run_25pct_in_3w"):
            g = _f(clim.get("climax_gain_pct")) or _f(sell.get("climax_15d_gain_pct"))
            evidence.append((f"🔺 Climax run {g:+.0f}% in 3 weeks" if g is not None
                             else "🔺 Climax run", "warn"))
        if tells.get("churning"):
            evidence.append(("🌀 Churning — heavy volume, no progress", "warn"))
        if tells.get("heavy_volume_down_day") or tells.get("largest_volume_down_in_move"):
            evidence.append(("⚠ Heaviest volume landed on a DOWN day", "warn"))
        if tells.get("high_volume_reversal"):
            evidence.append(("↩ High-volume reversal", "warn"))
        if tells.get("exhaustion_gap"):
            evidence.append(("⛽ Exhaustion gap", "warn"))
        bc = r.get("base_count")
        if isinstance(bc, (int, float)) and bc >= 4:
            evidence.append((f"🏗 Base #{int(bc)} — late stage", "muted"))

        # Three independent reads, not two: at two, a cautious tape put more
        # than HALF the 1,673-name universe on the board (measured 1,054 on
        # 2026-08-25) — a list that size is a market comment, not a short
        # list. "Aggressively" was the ask.
        if len(evidence) < 3:
            continue

        rs = _f(r.get("rs_rank"))
        # Stage 3 outranks stage 4 at equal evidence: HIS ask is the TOPPING
        # stage, and Minervini's short trigger (TTLAC §6) fires at the fresh
        # 200-day break — an RS-1 name a year into Stage 4 is a corpse, not
        # a setup. RS weakness stays as a mild tiebreak only.
        score = (len(evidence) * 10.0
                 + (clim.get("severity") or 0) * 3.0
                 + (sell.get("severity") or 0) * 2.0
                 + (8.0 if stg.get("stage") == 3 else 0.0)
                 + ((100.0 - rs) / 20.0 if rs is not None else 0.0))

        trend = r.get("trend") or {}
        lines = []
        for key, label, tone in (("ma200", "200d", "stop"), ("ma50", "50d", "neutral")):
            mv = _f(trend.get(key))
            if mv is not None:
                lines.append({"price": mv, "label": label, "tone": tone})

        badges = [{"text": ("S4 Decline" if stg.get("stage") == 4 else
                            ("S3 Topping · volume disagreement"
                             if stg.get("volume_disagreement") else "S3 Topping")),
                   "tone": "warn"}]
        badges += [{"text": t, "tone": tone} for t, tone in evidence[:5]]
        if len(evidence) > 5:
            # The cap keeps tiles readable; the count keeps it honest — a name
            # with 8 tells must not LOOK like a name with 5.
            badges.append({"text": f"+{len(evidence) - 5} more tells", "tone": "muted"})
        if sym_in_flash := (r.get("symbol") in sell_flash):
            badges.append({"text": "⚡ Sell burst at zone today", "tone": "warn"})

        picked.append({
            "symbol": (r.get("symbol") or "").upper(),
            "name": r.get("name"),
            "href": _href((r.get("symbol") or "").upper(), "supply"),
            "bars": [],
            "_bars": {"days": days},
            "bands": [],
            "lines": lines,
            "markers": [],
            "stats": [
                {"k": "Stage", "v": stg.get("label") or "—"},
                {"k": "Dist days", "v": f"{dd}↓ / {ad}↑"},
                {"k": "CMF", "v": f"{cmf:+.2f}" if cmf is not None else "—"},
                {"k": "RS", "v": f"{rs:.0f}" if rs is not None else "—"},
            ],
            "why": (f"{len(evidence)} distribution tells — " +
                    "; ".join(t for t, _ in evidence[:3])),
            "theme": _theme((r.get("symbol") or "").upper()),
            "badges": badges,
            "_score": score,
            "_m": tile_metrics(r),
        })

    # Bonde inverse — declining sales CONFIRM a short read (badge only;
    # fundamentals lag at tops, so never a gate).
    try:
        snaps = research.sales_snapshot([t["symbol"] for t in picked])
        for t in picked:
            gate, sales = _bonde_gate(snaps.get(t["symbol"]))
            if gate == "fail" and sales:
                gs = _f(sales.get("growth_yoy_pct"))
                t["badges"].append({"text": (f"📉 Sales {sales.get('tier')} "
                                              f"{gs:+.0f}%" if gs is not None
                                              else f"📉 Sales {sales.get('tier')}"),
                                    "tone": "warn"})
                t["_score"] += 5.0
    except Exception:
        pass

    out, meta = _finish(picked, limit, themes_first, days, sort, min_tier)
    return {"tiles": out, **meta,
            "matched": len(picked),
            "note": ("Stage 3 topping / Stage 4 decline with at least two independent "
                     "distribution reads, ranked by how aggressive the selling is. "
                     "Every tell is the book's own: stage characteristics TLSW "
                     "pp.73-76; down-days-on-volume p.76; largest drop since the "
                     "Stage 2 advance p.90; climax/churn/reversal TTLAC §9 "
                     "pp.186-188 (ebook); the 200-day break close-on-low is "
                     "Minervini's own Stage 4 short trigger, TTLAC §6. Declining "
                     "Bonde sales shown as confirmation only — fundamentals LAG at "
                     "tops. NOT an inverted buy list: none of this is backtested, "
                     "shorting risk is unlimited, and squeezes do not care about "
                     "chart stages — size accordingly."),
            "scan_generated_at": latest.get("generated_at")}


# Band-type lens for the gabbar tab (Ajay 2026-08-25: "may be a switch of
# select toggle for conservative 1 conservative 2 and aggressive"). "all"
# keeps the nearest-band read; a specific label re-measures every name
# against ONLY that band type, so "who is at their conservative 2 level"
# is one click, not a scan of the Conserv. stats.
GABBAR_LEVELS = ("all", "aggressive", "conservative 1", "conservative 2")


# Under Value gate (Ajay 2026-08-28: "undervalued stocks whose sales are
# incredible but their comparitive stock value is less.. Like Light path as
# an example"). PSG = price-to-sales DIVIDED BY revenue growth — a
# sales-based PEG. Calibrated on his archetype: LPTH at ~11.9x sales with
# +109% growth = PSG 0.11, so the bar sits at 0.15. Bonde tier must be
# strong (>=25%) or explosive (>=100%) first — "incredible sales" is the
# premise, cheapness alone is a value trap.
UNDERVALUE_MAX_PSG = 0.15
UNDERVALUE_TIERS = ("strong", "explosive")
UNDERVALUE_MAX_CANDIDATES = 120
# Base-effect guard: a company going from ~zero revenue to something posts
# +250,000% "growth" and any P/S — even JOBY's 59x — divides down to a
# PSG of ~0. That is a lottery ticket, not a mispriced grower. Growth is
# CAPPED here for the ratio, so past this point cheapness must come from
# the P/S side. LPTH (+109%) sits far below the cap and is untouched.
UNDERVALUE_GROWTH_CAP_PCT = 300.0
# 2026-11-12 (Ajay: "We got wrong numbers for Joby in sales in the undervalye
# can you verfy"). JOBY sat on 💎 at "+257493%" — sales growth measured off a
# $15,000 year-ago quarter. The cap above only tamed the RATIO; the tile still
# printed the arithmetic and the 120-name cut still ranked on it. Comparability
# is decided by ONE helper, `sepa.bonde.headline_sales_read` (his owner setting
# MIN_MATERIAL_BASE_REV, the headline pair with end dates), and a name it
# refuses is EXCLUDED before the cut with a count and its name — the board's
# existing missing-data pattern. Reason strings are imported, never retyped.
from sepa import bonde as SB  # noqa: E402 — light, dependency-free; reasons + floor live there
UV_QUARTER_STAT_KEY = "Rev quarter"       # NOT "Growth" — cardLadder folds that key
UV_EXCLUDED_REASON_ORDER = (SB.READ_BASE_TOO_SMALL, SB.READ_BASE_NON_POSITIVE,
                            SB.READ_BASE_MISSING, SB.READ_PAIR_MISMATCH)


def _uv_stale_clock():
    """(expected_quarter_idx, STALE_FILING_QUARTERS) — 🛡️'s stale-filing rule,
    borrowed by name for the 💎 `Rev quarter` word (a LABEL only; excluding a
    stale filing is HIS CALL). The only impure piece: it reads today's date.
    Any failure → (None, None), so the board never breaks on it."""
    try:
        from chart_maps import resiliency_tab as RES
        return (RES.expected_quarter_idx(datetime.now(ET).date()),
                int(RES.STALE_FILING_QUARTERS))
    except Exception as exc:                                   # noqa: BLE001
        log.debug("undervalue: stale clock unavailable: %s", exc)
        return None, None


def _uv_quarter_word(read: dict, ttm_q_end, expected_idx=None,
                     stale_quarters=None) -> tuple:
    """(state, words) for the 💎 `Rev quarter` stat. PURE.

    The fiscal quarter the growth % comes from, plus a word when the filing is
    stale by 🛡️'s rule (`STALE_FILING_QUARTERS` behind `expected_quarter_idx`,
    🛡️'s own served words) or when that quarter differs from the quarter the
    P/S revenue (Yahoo TTM, `ttm_q_end`) runs to. Same quarter = within
    `capital_returns.SAME_QUARTER_DAYS`. Never a computed or guessed quarter.
    """
    from sepa.capital_returns import SAME_QUARTER_DAYS
    from sepa.qoq import _iso_day

    read = read if isinstance(read, dict) else {}
    p = read.get("period")
    ge = read.get("period_end")
    li = read.get("latest_idx")
    if p is None:
        return "unknown", "quarter not on file"
    if (expected_idx is not None and stale_quarters is not None
            and li is not None and expected_idx - li >= stale_quarters):
        head = f"{p} (to {ge})" if ge is not None else f"{p}"
        return ("stale_filing",
                f"{head} · a latest filing {stale_quarters} or more quarters past due")
    g = _iso_day(ge) if ge is not None else None
    if ge is None or g is None:
        return "not_dated", f"{p} · not dated on file"
    ttm = _iso_day(ttm_q_end) if ttm_q_end is not None else None
    if ttm is None:
        return "ttm_unknown", f"{p} · P/S revenue quarter not on file"
    days = (ttm - g).days
    if days > SAME_QUARTER_DAYS:
        return ("growth_older",
                f"{p} (to {ge}) · older than the P/S revenue (to {ttm_q_end})")
    if days < -SAME_QUARTER_DAYS:
        return ("ttm_older",
                f"{p} (to {ge}) · newer than the P/S revenue (to {ttm_q_end})")
    return "same", f"{p}"


_UV_EXCLUDED_WORDS = {
    SB.READ_BASE_TOO_SMALL: lambda: f"under {_usd_short(SB.MIN_MATERIAL_BASE_REV)}",
    SB.READ_BASE_NON_POSITIVE: lambda: "at or below $0",
    SB.READ_BASE_MISSING: lambda: "missing on file",
    SB.READ_PAIR_MISMATCH: lambda: "not a year before the latest quarter on file",
}


def _uv_excluded_sentence(excluded: list) -> str:
    """The one note sentence naming every non-comparable name. PURE.

    Entries whose reason is not in UV_EXCLUDED_REASON_ORDER (e.g. no_figure)
    are IGNORED, never a KeyError; "" when no known entry remains."""
    known = [e for e in (excluded or [])
             if isinstance(e, dict) and e.get("reason") in UV_EXCLUDED_REASON_ORDER]
    if not known:
        return ""
    present = {e["reason"] for e in known}
    words = [_UV_EXCLUDED_WORDS[r]() for r in UV_EXCLUDED_REASON_ORDER if r in present]
    if len(words) == 1:
        clause = words[0]
    else:
        clause = ", ".join(words[:-1]) + " or " + words[-1]
    names = ", ".join(sorted(str(e.get("symbol")) for e in known))
    return (f"{len(known)} more had sales growth off a year-ago quarter {clause} "
            f"({names}) — a percentage off that base is arithmetic, not growth, "
            f"so they are excluded too, never ranked. ")


def psg_ratio(mkt_cap, rev_ttm, growth_yoy_pct):
    """Price/sales over growth (growth capped at UNDERVALUE_GROWTH_CAP_PCT).
    None whenever an input is missing or nonsensical — a fabricated
    valuation is worse than none."""
    try:
        mkt_cap = float(mkt_cap)
        rev_ttm = float(rev_ttm)
        growth = float(growth_yoy_pct)
    except (TypeError, ValueError):
        return None
    if mkt_cap <= 0 or rev_ttm <= 0 or growth <= 0:
        return None
    return (mkt_cap / rev_ttm) / min(growth, UNDERVALUE_GROWTH_CAP_PCT)


def _uv_band_state(zones, df, last):
    """(state, dist_pct) for the Under Value phase lens. PURE-ish.

    state: "in" (inside a demand band) | "near" (within APPROACH_NEAR_PCT
    above one AND falling per the demand scan's drift test) | "away" | None
    (no zones computed). The near test reuses demand_reentry's constants —
    one definition of "approaching" across every tab.
    """
    from supply_demand import demand_reentry as _dr

    if not zones:
        return None, None
    try:
        lp = float(last)
    except (TypeError, ValueError):
        return None, None
    demand = zones.get("demand_zones") or []
    for z in demand:
        lo, hi = z.get("lo"), z.get("hi")
        if lo is not None and hi is not None and lo <= lp <= hi:
            return "in", 0.0
    tops = [z.get("hi") for z in demand
            if z.get("hi") is not None and z["hi"] < lp]
    if not tops:
        return "away", None
    hi = max(tops)
    dist = (lp - hi) / lp * 100.0
    if dist > _dr.APPROACH_NEAR_PCT:
        return "away", round(dist, 2)
    try:
        closes = df["close"].tolist()
        ref = float(closes[-(_dr.APPROACH_DRIFT_BARS + 1)])
        drift = (float(closes[-1]) - ref) / ref * 100.0
    except Exception:
        return "away", round(dist, 2)
    if drift > -float(_dr.APPROACH_MIN_DRIFT_PCT):
        return "away", round(dist, 2)          # close, but rising = departing
    return "near", round(dist, 2)


def undervalue_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                     themes_first: bool = THEMES_FIRST_DEFAULT,
                     sort: str = DEFAULT_SORT,
                     min_tier: str = DEFAULT_MIN_TIER,
                     phase: str = "all") -> dict:
    """Under Value board: explosive sales, lagging price tag.

    Screen: Bonde tier strong/explosive across the whole universe (weekly
    research cache, one query) → top UNDERVALUE_MAX_CANDIDATES by growth →
    market cap (shares outstanding × last close) and TTM revenue (rev_ttm
    Mongo cache, time-boxed fills) → keep PSG <= UNDERVALUE_MAX_PSG.
    Missing shares or revenue EXCLUDES with a count — never a made-up
    ratio. Zones computed per finalist from the shared price frame, so the
    tab is "supply demand zones for the undervalued" exactly as asked.
    """
    from sepa import prices, research, rev_ttm as rev_mod
    from sepa import universe as universe_mod
    from supply_demand import price_zones as pz

    try:
        universe = universe_mod.load_universe("full")
    except Exception:
        universe = []
    snaps = {}
    try:
        snaps = research.decision_snapshot(universe)
    except Exception as exc:
        log.warning("undervalue: decision snapshot failed: %s", exc)

    # 2026-11-12: comparability is decided BEFORE the 120-name cut, so a
    # percentage off a near-zero (or ≤ 0, or missing, or misaligned) year-ago
    # quarter never takes a screening slot. No finite figure → skipped
    # uncounted, exactly as the `ratio is None` path below.
    cands, excluded = [], []
    for sym, snap in snaps.items():
        sales = (snap or {}).get("sales") or {}
        if sales.get("tier") in UNDERVALUE_TIERS and sales.get("growth_yoy_pct"):
            rd = SB.headline_sales_read(snap)
            if rd["reason"] == SB.READ_NO_FIGURE:
                continue
            if not rd["comparable"]:
                excluded.append({"symbol": sym, "reason": rd["reason"],
                                 "base_state": rd["base_state"],
                                 "base_rev": rd["base_rev"],
                                 "latest_rev": rd["latest_rev"],
                                 "period": rd["period"]})
                continue
            cands.append((sym, sales, rd))
    cands.sort(key=lambda t: -(t[1].get("growth_yoy_pct") or 0.0))
    cands = cands[:UNDERVALUE_MAX_CANDIDATES]
    excluded.sort(key=lambda e: e["symbol"])

    revs = rev_mod.bulk([s for s, _, _ in cands])
    q_ends = {}
    try:
        q_ends = rev_mod.quarter_ends([s for s, _, _ in cands]) or {}
    except Exception:
        q_ends = {}
    ei, stale_n = _uv_stale_clock()

    from short_interest import client as si_client
    flash_syms = _flash_symbols()
    tiles, no_rev, no_shares, too_rich = [], 0, 0, 0
    for sym, sales, rd in cands:
        rev = revs.get(sym)
        if not rev:
            no_rev += 1
            continue
        try:
            shares = si_client._shares_outstanding(sym)
        except Exception:
            shares = None
        if not shares:
            no_shares += 1
            continue
        df = None
        try:
            df = prices.load_prices(sym)
        except Exception:
            pass
        if df is None or not len(df):
            continue
        last = float(df["close"].iloc[-1])
        mkt_cap = shares * last
        ratio = psg_ratio(mkt_cap, rev, rd["pct"])
        if ratio is None:
            continue
        if ratio > UNDERVALUE_MAX_PSG:
            too_rich += 1
            continue

        zones = None
        try:
            zones = pz.compute(df)
        except Exception:
            zones = None
        bands = []
        for b in ((zones or {}).get("demand_zones") or [])[:2]:
            bands.append({"kind": "demand", "lo": float(b["lo"]),
                          "hi": float(b["hi"]), "label": "demand"})
        for b in ((zones or {}).get("supply_zones") or [])[:2]:
            bands.append({"kind": "supply", "lo": float(b["lo"]),
                          "hi": float(b["hi"]), "label": "supply"})

        ps = mkt_cap / rev
        g = rd["pct"]
        tail = df["close"].iloc[-min(len(df), 50):]
        avg_turnover = float((df["close"] * df["volume"])
                             .iloc[-min(len(df), 50):].mean())
        # Phase lens (Ajay 2026-08-31: "I need it in all the tabs possible").
        # A FILTER here, not a population switch: this board's population is a
        # valuation screen, and the default ("all") is the historical board
        # byte for byte. reached = inside a demand band; approaching = within
        # the demand scan's own near/drift standards above one. Same constants
        # imported so the tabs can never disagree on what "approaching" means.
        band_state, band_dist = _uv_band_state(zones, df, last)
        if phase == "reached" and band_state != "in":
            continue
        if phase == "approaching" and band_state != "near":
            continue

        badges = [
            {"text": f"💎 {ps:.1f}x sales vs +{g:.0f}% growth", "tone": "good"},
            _sales_badge(sales),
        ]
        if phase != "all" and band_state == "in":
            badges.insert(0, {"text": "\u25c9 in the demand band", "tone": "good"})
        elif phase != "all" and band_state == "near" and band_dist is not None:
            badges.insert(0, {"text": f"\u2192 {band_dist}% above the band",
                              "tone": "warn"})
        if sym in flash_syms:
            badges.append({"text": "⚡ Tape burst at zone", "tone": "good"})
        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "analysis"),
            "bars": [],
            "_bars": {"days": days},
            "bands": bands,
            "lines": [{"price": last, "label": "now", "tone": "now"}],
            "markers": [],
            "stats": [
                {"k": "P/S", "v": f"{ps:.1f}x"},
                {"k": "Rev YoY", "v": f"+{g:.0f}%"},
                {"k": UV_QUARTER_STAT_KEY,
                 "v": _uv_quarter_word(rd, q_ends.get(sym), ei, stale_n)[1]},
                {"k": "PSG", "v": f"{ratio:.3f}"},
                {"k": "Mkt cap", "v": _usd_short(mkt_cap)},
            ],
            "why": (f"{g:+.0f}% revenue growth priced at {ps:.1f}x sales "
                    f"(PSG {ratio:.2f}) — the market hasn't re-rated it yet"),
            "theme": _theme(sym),
            "badges": badges,
            "_score": -ratio * 1000.0,          # cheapest-for-growth first
            "_m": tile_metrics({"liquidity": {"avg_dollar_vol": avg_turnover},
                                "last_close": last}),
        })

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    gex_as_of = _gex_decor(out, "demand")
    return {"tiles": out, **meta,
            "phase": (phase if phase in ("reached", "approaching") else "all"),
            "matched": len(tiles),
            "gex_as_of": gex_as_of,
            "screened": len(cands),
            "no_rev_data": no_rev,
            "no_shares_data": no_shares,
            "priced_for_growth": too_rich,
            "growth_not_comparable": len(excluded),
            "growth_excluded": excluded,
            "note": (f"Bonde strong/explosive sales across the whole universe "
                     f"({len(cands)} screened), kept only when the price tag "
                     f"LAGS the growth: price-to-sales ÷ revenue growth (PSG) "
                     f"≤ {UNDERVALUE_MAX_PSG:g} — calibrated on LPTH (~12x "
                     f"sales at +109% = 0.11). {too_rich} growers already "
                     f"priced for it; {no_rev} lacked a revenue figure and "
                     f"{no_shares} a share count — excluded, never estimated. "
                     f"{_uv_excluded_sentence(excluded)}"
                     f"Backlog and contracts are not machine-readable, so "
                     f"check the story before the chart. Cheapest-for-growth "
                     f"ranks first."),
            "generated_at": None}



def undervalue_peer_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                          themes_first: bool = THEMES_FIRST_DEFAULT,
                          sort: str = DEFAULT_SORT,
                          min_tier: str = DEFAULT_MIN_TIER,
                          phase: str = "all") -> dict:
    """🏷️ Under Value → vs peers (Ajay 2026-09-29: "... Market cap and stock
    price is very low at least 50% low compared to peers", then "Use the same
    tab actually"). The whole scan ranked by discount to its industry peers'
    price-to-sales; every rule, word and number lives in
    `chart_maps.undervalue_peers` (UNMEASURED, display only). This builder only
    draws the tiles: zones, the phase lens (`_uv_band_state`, unchanged) and
    the shared plumbing. `undervalue_tiles` is untouched and stays the default.
    """
    from chart_maps import undervalue_peers as UVP
    from sepa import prices
    from supply_demand import price_zones as pz

    entry = UVP.read()
    counts = dict(entry.get("counts") or {})
    uvp_error = entry.get("error") or None
    flash_syms = _flash_symbols()
    tiles = []
    no_prices = 0
    phase_hidden = 0
    for row in entry.get("passed") or []:
        sym = row["symbol"]
        df = None
        try:
            df = prices.load_prices(sym)
        except Exception:
            pass
        if df is None or not len(df):
            no_prices += 1
            continue
        last = float(df["close"].iloc[-1])
        zones = None
        try:
            zones = pz.compute(df)
        except Exception:
            zones = None
        bands = []
        for b in ((zones or {}).get("demand_zones") or [])[:2]:
            bands.append({"kind": "demand", "lo": float(b["lo"]),
                          "hi": float(b["hi"]), "label": "demand"})
        for b in ((zones or {}).get("supply_zones") or [])[:2]:
            bands.append({"kind": "supply", "lo": float(b["lo"]),
                          "hi": float(b["hi"]), "label": "supply"})

        band_state, band_dist = _uv_band_state(zones, df, last)
        if phase == "reached" and band_state != "in":
            phase_hidden += 1
            continue
        if phase == "approaching" and band_state != "near":
            phase_hidden += 1
            continue

        parts = UVP.tile_parts(row)
        badges = [parts["badges"][0], _sales_badge(row.get("sales") or {})]
        badges.extend(parts["badges"][1:])
        if phase != "all" and band_state == "in":
            badges.insert(0, {"text": "\u25c9 in the demand band", "tone": "good"})
        elif phase != "all" and band_state == "near" and band_dist is not None:
            badges.insert(0, {"text": f"\u2192 {band_dist}% above the band",
                              "tone": "warn"})
        if sym in flash_syms:
            badges.append({"text": "⚡ Tape burst at zone", "tone": "good"})
        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "analysis"),
            "bars": [],
            "_bars": {"days": days},
            "bands": bands,
            "lines": [{"price": last, "label": "now", "tone": "now"}],
            "markers": [],
            "stats": parts["stats"],
            "why": parts["why"],
            "theme": _theme(sym),
            "badges": badges,
            "_score": -float(row["ratio"]) * 1000.0,   # deepest discount first
            # NEVER spread flat: ATTACH_OWNED_KEYS belong to the attach passes.
            "_m": tile_metrics(row.get("scan_row") or {}),
        })

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    gex_as_of = _gex_decor(out, "demand")
    # Round 2 (2026-09-29): an empty board says WHY. A failed read is never
    # "no name passes"; EMPTY_NOTE only when nothing passed the four legs;
    # names that passed but were filtered out are named with their filter.
    passed_n = int(counts.get("passed") or 0)
    dropped_thin = int(meta.get("dropped_thin", 0) or 0)
    if out:
        note = UVP.NOTE
    elif uvp_error:
        note = UVP.header(counts, uvp_error)
    elif passed_n == 0:
        note = UVP.EMPTY_NOTE
    else:
        note = UVP.hidden_note(
            passed_n, phase=phase, phase_hidden=phase_hidden, no_prices=no_prices,
            min_tier=min_tier, dropped_thin=dropped_thin,
            no_bars=max(0, len(tiles) - dropped_thin))
    return {"tiles": out, **meta,
            "phase": (phase if phase in ("reached", "approaching") else "all"),
            "matched": len(tiles),
            "gex_as_of": gex_as_of,
            "screened": int(counts.get("scanned") or 0),
            "note": note,
            "generated_at": None,
            "_uvp_entry": {"counts": {**counts, "dropped_thin": dropped_thin},
                           "error": uvp_error}}

def gabbar_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                 themes_first: bool = THEMES_FIRST_DEFAULT,
                 sort: str = DEFAULT_SORT,
                 min_tier: str = DEFAULT_MIN_TIER,
                 level: str = "all",
                 touching_only: bool = False,
                 phase: str = "all") -> dict:
    """Gabbar's Price Levels board (Ajay 2026-08-25: "create a tab for gabbars
    price level and if anything is touching the gabbars levels").

    The bands are veerenj's hand-curated buy zones, already mirrored in
    catalysts/gabbar_levels.py for the SEPA candidate page. This board turns
    the per-ticker lookup inside out: all 66 covered names, TOUCHING first.

    * "Touching" reuses price_zones.NEAR_PCT — one scale for "at a level"
      across the whole app (the same constant Trade Flash gates on).
    * The bands are a snapshot of the author's judgment, not a computation.
      The snapshot date rides on the board note because a 3-month-old level
      on a moved stock is an opinion about a different chart.
    * Liquidity floor works like every scan tab: avg $ turnover is computed
      from the same cached daily frame the tile is drawn from.
    """
    from catalysts import gabbar_levels as GL
    from supply_demand.price_zones import NEAR_PCT
    from sepa import research

    lens = level if isinstance(level, str) and level.strip().lower() in GABBAR_LEVELS \
        else "all"
    lens = lens.strip().lower() if isinstance(lens, str) else "all"

    covered = GL.list_covered_symbols()
    snaps = research.sales_snapshot(covered)
    # ONE live-quote call for the whole covered list (2026-09-21). The loop
    # below loaded 60-day bars per name and `_finish` then re-attaches the
    # request's own `days` — two per-symbol snapshot fetches each, 66 names.
    _psnaps = _bulk_snaps(covered)
    flash_syms = _flash_symbols()
    tiles, dropped_weak, without_level = [], 0, 0
    away_hidden = 0
    for sym in covered:
        payload = GL.get_bands(sym)
        if not payload or not payload.get("bands"):
            continue
        # Bonde read (Ajay 2026-08-25 "pradeep bonde's sales and revenus
        # quarter logic", REVISED 2026-08-27: "dont suppress show with a
        # chip"). Weak/declining sales no longer hide a hand-drawn level —
        # they wear the 📉 warn chip (same vocabulary as the topping tab)
        # and rank LAST in their state group, below even unknown-sales
        # names. The knife warning is on the tile instead of in a count.
        gate, sales = _bonde_gate(snaps.get(sym))
        if gate == "fail":
            dropped_weak += 1
        bars = bars_for(sym, days=60, snap=_snap_for(_psnaps, sym))
        if not bars:
            continue
        last = _f(bars[-1].get("c"))
        if not last:
            continue
        tail = bars[-50:]
        avg_turnover = sum((b.get("c") or 0) * (b.get("v") or 0) for b in tail) / max(1, len(tail))

        # Nearest band by edge distance; inside any band wins outright.
        # Under a lens, only bands of the chosen label are measured — a name
        # the author never drew that band for is dropped (and counted), not
        # shown with a fabricated distance.
        read_bands = payload["bands"] if lens == "all" else [
            b for b in payload["bands"]
            if str(b.get("label") or "").strip().lower() == lens]
        if not read_bands:
            without_level += 1
            continue
        state, best_label, best_dist = None, None, None
        best_lo, best_hi = None, None
        for b in read_bands:
            lo, hi = _f(b.get("lo")), _f(b.get("hi"))
            if lo is None or hi is None:
                continue
            if lo <= last <= hi:
                state, best_label, best_dist = "in", b.get("label"), 0.0
                best_lo, best_hi = lo, hi
                break
            edge = lo if last < lo else hi
            dist = abs(last - edge) / last * 100.0
            if best_dist is None or dist < best_dist:
                best_label, best_dist = b.get("label"), dist
                best_lo, best_hi = lo, hi
        if best_dist is None:
            continue
        # Which side of the NEAREST band the print sits (review 2026-09-14,
        # G2/G4): 'past' used to be judged against the HIGHEST band, so a
        # name between two bands (ISRG/CRWD/CLX) read as a broken level, and
        # a name that had closed THROUGH its band (NFLX, six closes under)
        # wore a touch chip with no 'below' in it.
        side = "above" if last > best_hi else "below" if last < best_lo else "in"
        if state != "in":
            state = "near" if best_dist <= NEAR_PCT else "away"

        # Conservative entries (Ajay 2026-08-25: "In gabbars levels can you
        # show me conservative entries please"). The author labels each band
        # "aggressive" (shallowest) or "conservative N" (deeper discounts);
        # the nearest-band read above is label-blind, so a name camped at its
        # deep level looked identical to one at its chase level. Track the
        # nearest CONSERVATIVE band separately so the tile can say which one
        # the price is actually offering.
        def _is_cons(label) -> bool:
            return str(label or "").startswith("conservative")

        cons_state, cons_dist, cons_lo, cons_hi = None, None, None, None
        for b in payload["bands"]:
            if not _is_cons(b.get("label")):
                continue
            lo, hi = _f(b.get("lo")), _f(b.get("hi"))
            if lo is None or hi is None:
                continue
            if lo <= last <= hi:
                cons_state, cons_dist, cons_lo, cons_hi = "in", 0.0, lo, hi
                break
            edge = lo if last < lo else hi
            d = abs(last - edge) / last * 100.0
            if cons_dist is None or d < cons_dist:
                cons_dist, cons_lo, cons_hi = d, lo, hi
        # Touching-only OPT-IN (flipped 2026-08-27, "can you just show me all
        # of them there? And just rank them by whcih where one are in the
        # zones" — the full ladder, in-band first, is the default again; the
        # checkbox narrows to at-the-level names when he wants the 08-26
        # "is anything AT his levels" view).
        if touching_only is True and state == "away":
            away_hidden += 1
            continue
        # Phase lens (Ajay 2026-08-31: "I need it in all the tabs possible").
        # The board already classifies every name in/near/away against the
        # hand-drawn bands, so the lens filters a state that exists — reached =
        # inside a band, approaching = near one. Default "all" keeps the
        # historical distance ladder byte for byte.
        if phase == "reached" and state != "in":
            continue
        if phase == "approaching" and state != "near":
            continue

        if cons_dist is not None and cons_state != "in":
            cons_state = "near" if cons_dist <= NEAR_PCT else "away"
        # The +250 group boost only means something in "all" mode — under a
        # lens every measured band shares one label and the boost would be a
        # constant offset.
        at_conservative = (lens == "all" and _is_cons(best_label)
                           and state in ("in", "near"))

        bands = [{"kind": "demand", "lo": float(b["lo"]), "hi": float(b["hi"]),
                  "label": f"Gabbar · {b.get('label') or 'band'}"}
                 for b in payload["bands"]]

        if state == "in":
            why = f"inside Gabbar's {best_label} band right now"
        elif state == "near":
            why = f"{best_dist:.1f}% {side} Gabbar's {best_label} band"
        else:
            why = f"{best_dist:.0f}% {side} the nearest Gabbar band ({best_label})"

        badges = []
        icon = "🛡️" if _is_cons(best_label) else "🎯"
        if state == "in":
            badges.append({"text": f"{icon} In Gabbar band ({best_label})",
                           "tone": "good"})
        elif state == "near":
            badges.append({"text": f"{icon} {best_dist:.1f}% {side} {best_label}",
                           "tone": "warn"})
        # G1 (review 2026-09-14): a table row scaled for a verified split
        # says so on the tile — the author drew the level on the old shares.
        split = _f(payload.get("split_adjusted"))
        if split and split != 1:
            badges.append({"text": (f"✂️ Levels ÷{split:g} for the "
                                     f"{payload.get('split_date') or 'stock'} split"),
                           "tone": "muted"})
        if gate == "pass" and sales:
            badges.append(_sales_badge(sales))
        elif gate == "fail" and sales:
            gs = _f(sales.get("growth_yoy_pct"))
            badges.append({"text": (f"📉 Sales {sales.get('tier')} {gs:+.0f}%"
                                     if gs is not None
                                     else f"📉 Sales {sales.get('tier')}"),
                           "tone": "warn"})
        elif gate == "unknown":
            badges.append({"text": "❔ Sales data missing", "tone": "muted"})
        if sym in flash_syms:
            badges.append({"text": "⚡ Tape burst at zone", "tone": "good"})

        # Touching sorts first, then by proximity. 1000-scale keeps IN ahead
        # of every NEAR ahead of every AWAY regardless of raw distances; an
        # unknown-sales name ranks after every Bonde-passing one in its state.
        rank = {"in": 2000.0, "near": 1000.0}.get(state, 0.0) - best_dist
        # A conservative-band touch is the deeper discount — it leads its
        # state group. +250 stays inside the 1000-per-state bucket, so a
        # conservative NEAR can never outrank an aggressive IN.
        if at_conservative:
            rank += 250.0
        if gate == "unknown":
            rank -= 500.0
        elif gate == "fail":
            rank -= 800.0            # visible, chipped, and last in its group

        tiles.append({
            "symbol": sym,
            "name": _name_for(sym),
            "href": _href(sym, "supply"),
            "bars": [],
            "_bars": {"days": days},
            "bands": bands,
            "lines": [],
            "markers": [],
            "stats": [
                {"k": "Level", "v": str(best_label or "—")},
                {"k": "Dist", "v": ("in band" if state == "in" else f"{best_dist:.1f}%")},
                {"k": "Conserv.", "v": ("—" if cons_dist is None else
                                        "in band" if cons_state == "in" else
                                        f"{cons_lo:g}–{cons_hi:g} · {cons_dist:.1f}%")},
                {"k": "Avg $/day", "v": _usd_short(avg_turnover)},
            ],
            "why": why,
            "theme": _theme(sym),
            "badges": badges,
            "_score": rank,
            "_m": {**tile_metrics({"liquidity": {"avg_dollar_vol": avg_turnover},
                                   "last_close": last})},
        })

    out, meta = _finish(tiles, limit, themes_first, days, sort, min_tier,
                        snaps=_psnaps)
    touching = sum(1 for t in tiles
                   if any((b.get("text") or "").startswith(("🎯", "🛡️"))
                          for b in t.get("badges") or []))
    cons_touching = sum(1 for t in tiles
                        if any((b.get("text") or "").startswith("🛡️")
                               for b in t.get("badges") or []))
    attr = GL.BAND_ATTRIBUTION
    tracked_stubs = list(getattr(GL, "TRACKED_NO_LEVELS", ()) or ())
    return {"tiles": out, **meta,
            "phase": (phase if phase in ("reached", "approaching") else "all"),
            "tracked_no_levels": tracked_stubs,
            "matched": len(tiles),
            "touching": touching,
            "conservative_touching": cons_touching,
            "weak_sales_flagged": dropped_weak,
            "level": lens,
            "level_choices": list(GABBAR_LEVELS),
            "without_level": without_level,
            "touching_only": touching_only is True,
            "away_hidden": away_hidden,
            "note": (f"Hand-curated buy zones from {attr.get('source')} "
                     f"({attr.get('author')}, {attr.get('license')}), snapshot "
                     f"{attr.get('snapshot_date')} — the author's judgment, not a "
                     f"computation, and levels this old describe the chart as it "
                     f"was then. Touching names sort first; 🛡️ marks a name at its CONSERVATIVE (deeper "
                     f"discount) band, which leads its group. Bonde sales read: "
                     f"{dropped_weak} covered name(s) wear the 📉 weak/declining "
                     f"chip and rank last — a level under a shrinking business "
                     f"is the knife, so it is flagged, not hidden."
                     + (f" Lens: {lens} — distances measure that band type only; "
                        f"{without_level} covered name(s) have no such band and "
                        f"are hidden." if lens != "all" else "")
                     + (f" Touching only: {away_hidden} covered name(s) more "
                        f"than {NEAR_PCT:g}% from every band are hidden — untick "
                        f"to see the full distance ladder."
                        if touching_only is True and away_hidden else "")
                     + (f" The author also tracks {len(tracked_stubs)} names "
                        f"with NO levels drawn yet ({', '.join(tracked_stubs[:5])}, "
                        f"…) — they sit as empty stubs in his script and cannot "
                        f"appear here until he draws them."
                        if tracked_stubs else "")),
            "generated_at": None}


# ---------------------------------------------------------------------------
# tab — ICT (took the Into Supply slot, 2026-09-03)
# ---------------------------------------------------------------------------
def ict_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
              themes_first: bool = THEMES_FIRST_DEFAULT,
              sort: str = DEFAULT_SORT,
              min_tier: str = DEFAULT_MIN_TIER,
              bias: str = "all", micro: str = "60m") -> dict:
    """ICT Strategy — daily key levels, the dormant 60-minute loop.

    Ajay 2026-09-03 (late): "create a new chart maps tab for ICT Strategy,
    replace supply tab with this new tab." Concepts from his spec + Jesse
    Rogers' video (ict/engine.py carries the URL and timestamps); every
    threshold the video does not give is an owner setting and is returned
    in `params` so the page can list it under the board.

    Reads `ict.engine.cached_or_warm` — the Mongo doc the 15-minute cron
    writes. Never scans on the request path: a stale doc answers with its
    rows and warming:true while a daemon thread refreshes it.

    Tile geometry lives in ict/board.py (pure): accumulation range + gaps +
    entry zone as bands, stop/target/key levels as lines, MANIP/MSS/IFVG as
    dated markers on the DAILY chart (each 60m bar placed by its ET date).
    """
    from ict import board as IB
    from ict import engine as IE

    want = bias if bias in ("all", "bullish", "bearish") else "all"
    tf = micro if micro in IE.MICRO_TFS else IE.MICRO_TF_DEFAULT
    data = IE.cached_or_warm(limit=LIMIT_MAX, micro_tf=tf)
    rows = list(data.get("rows") or [])
    tiles = IB.tiles_from_rows(rows, bias=want, href=_href, name_for=_name_for,
                               theme=_theme, metrics=tile_metrics)
    matched = len(tiles)
    tiles, meta = _finish(tiles, limit, themes_first, days, sort, min_tier)
    warming = bool(data.get("warming"))
    counts = {"macro_n": data.get("macro_n") or 0, "tapped_n": data.get("tapped_n") or 0,
              "micro_n": data.get("micro_n") or 0, "rows": len(rows), "matched": matched}
    if warming and not rows:
        note = "first ICT scan running — daily levels over the $1B+ universe, then the 60-minute loop on the tapped names…"
    elif warming:
        note = "showing the last scan while a fresh one runs"
    elif not rows:
        note = "no name has tapped a daily key level in the last two sessions — the 60-minute loop is dormant"
    elif not tiles and matched == 0:
        note = f"no {want} setups in the last scan"
    else:
        note = None
    return {"tiles": tiles, **meta, "note": note, "warming": warming,
            "as_of": data.get("as_of"), "generated_at": data.get("as_of"),
            "cached": bool(data.get("cached")), "stale_sec": data.get("stale_sec"),
            "truncated": bool(data.get("truncated")),
            "counts": counts, "bias": want, "micro": tf,
            "params": data.get("params") or IE.params(),
            "source": data.get("source") or IE.SOURCE,
            "disclaimer": IE.DISCLAIMER}



# ---------------------------------------------------------------------------
# Study overlays — AMD / Fibonacci / mean reversion (Ajay 2026-09-12)
# ---------------------------------------------------------------------------
# "I wanna be able to toggle AMD ... and Fibonacci", "Also mean reversion
# please on 1 year charts", then "Basically any chart time frame add this
# newly please" — so they attach to EVERY tab, computed from the same window
# the tile is drawn on rather than a fixed 252 bars.
#
# Attached HERE, once, after the tab dispatcher, instead of inside each of the
# twelve tile builders. One call site means one definition: a tab cannot end up
# with a differently-computed fib from its neighbour.
#
# ALL THREE ARE UNCITED AND UNMEASURED, and all three gate nothing. They ride
# in their own band kinds and line tones (`amd_*`, tone `amd` / `fib` /
# `meanrev`) so the frontend routes them to their own checkboxes and they can
# never be mistaken for the demand/supply levels he trades. They are also OFF
# by default — see chartOverlays.DEFAULT_ON.
STUDY_MAX_TILES = 60          # a bound, so a wide board cannot turn into a scan


def _study_overlays(df, days: int, *, keltner_lines: bool = True) -> dict:
    """{"bands": [...], "lines": [...], "markers": [...]} for one frame. Never
    raises.

    `keltner_lines=False` (2026-09-14) drops the three FLAT channel lines when
    the tile already carries the channel as CURVES. Both were being sent: the
    curve fix of 2026-09-13 added the bending channel but left these behind,
    so a tile with the Keltner box ticked drew the curve AND three horizontal
    lines at the last bar's values, with two "KC upper 223.51" labels fighting
    for the same pixels — half of the exact MU complaint, still on screen.
    """
    bands, lines, markers = [], [], []
    try:
        from supply_demand import amd as _amd
        o = _amd.chart_overlay(df)
        bands.extend(o.get("bands") or [])
        lines.extend(o.get("lines") or [])
        markers.extend(o.get("markers") or [])
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: amd overlay failed: %s", exc)
    try:
        from supply_demand import fib as _fib
        lines.extend(_fib.chart_lines(df))
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: fib overlay failed: %s", exc)
    try:
        from supply_demand import meanrev as _mr
        lines.extend(_mr.chart_lines(df))
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: meanrev overlay failed: %s", exc)
    if keltner_lines:
        try:
            from supply_demand import keltner as _kc
            lines.extend(_kc.chart_lines(df))
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: keltner overlay failed: %s", exc)
    return {"bands": bands, "lines": lines, "markers": markers}


SQUEEZE_MARKER_KIND = "kc_sq"


def _squeeze_markers(bars: list, df) -> list:
    """One dated marker per bar the TTM squeeze is ON, for the bars this tile
    draws. The dot row is what the construction actually looks like on a
    chart; without it "squeeze 6b" is a claim the eye cannot check."""
    if not bars:
        return []
    try:
        from supply_demand import keltner as KC
        ser = KC.squeeze_series(df)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: squeeze series failed: %s", exc)
        return []
    if not ser:
        return []
    on = {d for d, v in zip(ser["dates"], ser["on"]) if v}
    return [{"date": str(b.get("t")), "kind": SQUEEZE_MARKER_KIND}
            for b in bars if str(b.get("t")) in on]


def _keltner_curves(tile: dict, df) -> None:
    """Draw the Keltner channel as three CURVES on one tile, in place.

    Ajay 2026-09-13 (MU): *"I was hoping to see the KC bands like this but it
    should flat horizontal. Are they accurate?"* They were accurate for the
    last bar and drawn across every bar, which made them wrong everywhere else.
    A `line` in this payload is one price and renders horizontally by
    definition, so the channel needs its own carrier: `curves`, a value per
    bar, aligned to the tile's own bars BY DATE rather than by position.

    By date and not by slicing: the tile's bars can carry today's live
    extended-hours bar (`prices.with_today_bar`), which the cached frame this
    channel is computed from does not have, so a positional tail would shift
    the whole channel one bar left. A date with no channel value (the EMA/ATR
    warm-up at the left edge of a long frame) becomes a gap, never a guess.
    """
    bars = tile.get("bars") or []
    if not bars:
        return
    if any((c or {}).get("tone") == "keltner" for c in (tile.get("curves") or [])):
        return          # the channel is already on this tile (the 🌀 KC tab)
    try:
        from supply_demand import keltner as KC
        ser = KC.channel_series(df)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: keltner series failed: %s", exc)
        return
    if not ser:
        return
    by_date = {d: i for i, d in enumerate(ser["dates"])}
    curves = []
    for key, label in (("upper", "KC upper"), ("mid", "KC mid"),
                       ("lower", "KC lower")):
        vals = [(ser[key][by_date[str(b.get("t"))]]
                 if str(b.get("t")) in by_date else None) for b in bars]
        if not any(v is not None for v in vals):
            continue
        curves.append({"tone": "keltner", "label": label, "values": vals})
    if curves:
        tile["curves"] = list(tile.get("curves") or []) + curves
        # The squeeze as a DOT ROW (2026-09-14), aligned by date like the
        # curves. It rides with the channel so one checkbox governs both.
        dots = _squeeze_markers(bars, df)
        if dots:
            tile["markers"] = list(tile.get("markers") or []) + dots


def _attach_verdicts(tile: dict, df) -> None:
    """Put the Keltner and AMD verdicts ON one tile, in place.

    Ajay 2026-09-13 asked for a verdict "when I check those boxes in the
    charts", so the sentence is gated the same way the drawing is: each badge
    carries `group`, and `chartOverlays.filterTile` drops a badge whose family
    is unticked exactly as it already drops that family's bands and lines. One
    checkbox governs the band, the line and the sentence — they can never
    disagree about whether the reader asked to see AMD.

    The words come from `turning_bullish.verdict_text`, the same helper the two
    boards use, so a name's tile and the board listing it cannot say different
    things about it.
    """
    try:
        from supply_demand import turning_bullish as TB
        v = TB.verdicts(df)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: verdicts failed: %s", exc)
        return
    if not v:
        return
    badges = list(tile.get("badges") or [])
    present = {(b or {}).get("group") for b in badges}
    for group in ("keltner", "amd"):
        r = v.get(group)
        if not r:
            continue
        # A 🌀 tile already carries its own family's verdict; ticking another
        # study box must not print it twice (2026-09-14, 'AMD raided · 1d ago'
        # ×2 on the Raided tab).
        if group in present:
            continue
        text, tone = TB.verdict_text(group, r)
        if not text:
            continue
        badges.append({"text": text, "tone": tone, "group": group})
    if badges:
        tile["badges"] = badges
    # The full reads ride along so a caller (and the tests) can assert on the
    # grade itself rather than parsing an English sentence.
    tile["verdict"] = {**(tile.get("verdict") or {}), **v}


def _dedupe_bands(bands: list) -> list:
    out, seen = [], set()
    for b in bands:
        key = ((b or {}).get("kind"), round(_num((b or {}).get("lo")) or 0, 4),
               round(_num((b or {}).get("hi")) or 0, 4))
        if key in seen:
            continue
        seen.add(key)
        out.append(b)
    return out


def _dedupe_lines(lines: list) -> list:
    out, seen = [], set()
    for l in lines:
        key = ((l or {}).get("tone"), round(_num((l or {}).get("price")) or 0, 4))
        if key in seen:
            continue
        seen.add(key)
        out.append(l)
    return out


def _dedupe_markers(markers: list) -> list:
    out, seen = [], set()
    for m in markers:
        key = ((m or {}).get("kind"), str((m or {}).get("date")))
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
    return out


# ---------------------------------------------------------------------------
# 🌀 EVERY AMD RAID on the daily Support tile (Ajay 2026-09-24).
#
# ORCL read "AMD raided · today" on the 🏛️ POTUS tile and "AMD marked up ·
# 14d ago" on the ticker page: the verdict is graded on the cached frame, whose
# last row is today's UNFINISHED bar (rewritten hourly), and the detector keeps
# only the latest cycle. Asked, he said: *"Show all the possible raids, past
# ones too and todays too."* And on the two base floors: *"Keep both as they
# are."*
#
# So: PAST raids read CLOSED bars only (`demand_reentry.split_today_partial`)
# and never flip in the session; TODAY's is `amd.provisional_raid` — the same
# walk on the closed bars plus one synthetic row built from the candle the
# chart draws and the now-line print — labelled not closed. The verdict chip,
# the 🌀 tab and every constant are untouched. DISPLAY ONLY: nothing sorts,
# filters, gates, pushes, sizes or enters on `amd_raids`.
# ---------------------------------------------------------------------------
# Which directions get numbered circles on the chart. HIS CALL: high raids are
# listed and counted, not drawn — the verdict beside the chip is bullish only
# and circles for both would roughly double the marks on a dense tile.
AMD_RAID_DRAW_DIRS = ("bullish",)

_AMD_RAID_DIRS = ("bullish", "bearish")
_AMD_RAID_PREFIX = {"bullish": "", "bearish": "H"}

AMD_RAIDS_VERDICT_BASIS_NOTE = (
    "The AMD chip beside this is graded on the cached daily bar, which already "
    "holds today's unfinished bar (refreshed about hourly) — so it can change "
    "during the session and can disagree with this chip. These rows read closed "
    "bars only.")


def _amd_raids_note() -> str:
    """The honesty line, built from the ONE measured constant — never retyped."""
    try:
        from rotation.hottest_amd import AMD_MEASURED as M
        return ("Display only — nothing sorts, alerts, gates or buys on these rows. "
                "AMD is uncited. Measured {date} on {population}: a fresh raid "
                "reached the base top LESS often than a like-for-like bar inside "
                "its own base — {claim} — INVERTED. Entering at the raid low has "
                "not been measured.").format(date=M["date"],
                                             population=M["population"],
                                             claim=M["claim"])
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: AMD_MEASURED unavailable: %s", exc)
        return ("Display only — AMD is uncited; the measurement could not be "
                "loaded.")


def _amd_today_bar(tile: dict, last_t: Optional[str]) -> Optional[dict]:
    """Today's candle as the chart DRAWS it plus the now-line print, or None
    when there is no live print. A pre-market bar (`s: "pre"`) has no session
    extreme yet — its low/high are the one pre-market print, not a session."""
    px = _num((tile or {}).get("live_price"))
    if px is None or px <= 0 or not last_t:
        return None
    bars = (tile or {}).get("bars") or []
    last = (bars[-1] if bars else None) or {}
    pre = last.get("s") == "pre"
    lo = None if pre else _num(last.get("l"))
    hi = None if pre else _num(last.get("h"))
    if lo is not None and lo <= 0:
        lo = None
    if hi is not None and hi <= 0:
        hi = None
    return {"date": last_t, "price": px, "day_low": lo, "day_high": hi}


def _et_now(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(ET)
    return now.astimezone(ET) if now.tzinfo is not None else now


def _attach_amd_raids(tile: dict, df, *, now: Optional[datetime] = None) -> None:
    """`tile["amd_raids"]` — every AMD raid on closed bars plus today's
    provisional read. In place; never raises (a failure leaves None)."""
    try:
        _attach_amd_raids_inner(tile, df, now=now)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: amd raids for %s failed: %s",
                  (tile or {}).get("symbol"), exc)
        try:
            tile["amd_raids"] = None
        except Exception:                                      # noqa: BLE001
            pass


def _attach_amd_raids_inner(tile: dict, df, *, now: Optional[datetime]) -> None:
    from supply_demand import amd as A
    from supply_demand.demand_reentry import split_today_partial
    now_et = _et_now(now)
    closed, partial = split_today_partial(df, now_et=now_et)
    if closed is None or len(closed) < A.MIN_BASE_BARS + 2:
        tile["amd_raids"] = None
        return
    walks = {d: A.find_raids(closed, direction=d) for d in _AMD_RAID_DIRS}

    dates = [str((b or {}).get("t"))[:10] for b in (tile.get("bars") or [])]
    view = set(dates)
    last_t = dates[-1] if dates else None
    last_closed = _row_date(closed.index[-1])
    # The tile draws a bar AFTER the last closed one (today's live candle):
    # every closed raid is one bar older on this chart than on the closed
    # frame — whether or not a live print exists.
    shift = 1 if last_t and last_t > last_closed else 0
    today_bar = _amd_today_bar(tile, last_t) if shift else None

    rows = []
    for d in _AMD_RAID_DIRS:
        for r in walks[d]["raids"]:
            r = dict(r)
            r.pop("idx", None)
            r["bars_ago"] = int(r["bars_ago"]) + shift
            r["in_view"] = r.get("date") in view
            r["closed"] = True
            rows.append(r)

    # Numbering per direction: a chain gets a number when any member is on
    # this chart, ordered by its root's date.
    numbered: dict = {}
    count_c = {}
    for d in _AMD_RAID_DIRS:
        pre = _AMD_RAID_PREFIX[d]
        drows = [r for r in rows if r["direction"] == d]
        roots = sorted({r["chain_root"] for r in drows
                        if r["in_view"] and r.get("chain_root")})
        for k, root in enumerate(roots, 1):
            numbered[(d, root)] = k
        count_c[d] = len(roots)
        for r in drows:
            k = numbered.get((d, r.get("chain_root")))
            if k is None:
                r["n"], r["mark"] = None, None
            else:
                seq = r.get("sweep_seq") or 1
                r["n"] = k
                r["mark"] = pre + (str(k) if seq == 1 else "%d·%d" % (k, seq))

    today = []
    if today_bar:
        for d in _AMD_RAID_DIRS:
            pre = _AMD_RAID_PREFIX[d]
            e = A.provisional_raid(closed, open_base=walks[d]["open_base"],
                                   date=today_bar["date"], price=today_bar["price"],
                                   day_low=today_bar["day_low"],
                                   day_high=today_bar["day_high"], direction=d)
            if not e:
                continue
            e["date"] = today_bar["date"]
            e["bars_ago"] = 0
            e["price_source"] = "now_line"
            e["reason"] = (NO_SESSION_LOW_REASON if e["state"] == AMD_FLIGHT_UNKNOWN
                           else None)
            if e["state"] == "reclaimed":
                seq = e.get("sweep_seq") or 1
                k = numbered.get((d, e.get("chain_root")))
                if k is None:
                    k = count_c[d] + 1
                e["n"] = k
                e["mark"] = pre + ("%d·%d" % (k, seq) if seq > 1 else str(k))
            elif e["state"] == "sweeping":
                e["n"], e["mark"] = None, "?"
            else:
                e["n"], e["mark"] = None, None
            e["text"] = A.provisional_text(e)
            today.append(e)

    rows.sort(key=lambda r: (str(r.get("date") or ""),
                             0 if r["direction"] == "bullish" else 1))
    for r in rows:
        r["text"] = A.raid_row_text(r)

    chains_in_view = {d: count_c[d] for d in _AMD_RAID_DIRS}
    rows_in_view = {d: sum(1 for r in rows if r["direction"] == d and r["in_view"])
                    for d in _AMD_RAID_DIRS}
    resweeps_in_view = {d: sum(1 for r in rows if r["direction"] == d and r["in_view"]
                               and (r.get("sweep_seq") or 1) > 1)
                        for d in _AMD_RAID_DIRS}
    chains_off_view = len({(r["direction"], r.get("chain_root")) for r in rows
                           if (r["direction"], r.get("chain_root")) not in numbered})

    draw_dirs = list(AMD_RAID_DRAW_DIRS)
    summary = A.raids_summary(chains_in_view, rows_in_view, resweeps_in_view,
                              chains_off_view, draw_dirs)
    note = _amd_raids_note()
    verdict_basis_note = AMD_RAIDS_VERDICT_BASIS_NOTE if partial is not None else None
    chip = A.raids_chip(chains_in_view, today, chains_off_view)
    if chip:
        chip = {**chip, "title": "\n".join(p for p in (verdict_basis_note, summary, note) if p)}

    frame_from = _row_date(closed.index[0])
    through = last_closed
    today_et = now_et.date().isoformat()
    basis = "Closed daily bars %s → %s." % (frame_from, through)
    if through == today_et and partial is None:
        basis += (" Today's bar counts as closed from 16:00 ET but is priced off the "
                  "last hourly patch until the 16:30 ET post-close scan rewrites it — "
                  "a raid on today's bar can still appear or drop until then.")
    else:
        basis += " Past raids do not change during the session."
    if today:
        basis += (" Today is not closed — read from the chart's live print %.2f and "
                  "today's candle. 'Not closed' follows the app's 16:00 ET clock, so "
                  "on a 13:00 half-day it still reads not closed until 16:00."
                  % today_bar["price"])

    tile["amd_raids"] = {
        "raids": rows,
        "today": today,
        "draw_dirs": draw_dirs,
        "chains_in_view": chains_in_view,
        "rows_in_view": rows_in_view,
        "resweeps_in_view": resweeps_in_view,
        "chains_off_view": chains_off_view,
        "n_all": len(rows),
        "chip": chip,
        "summary": summary,
        "basis": basis,
        "verdict_basis_note": verdict_basis_note,
        "note": note,
        "through": through,
        "frame_from": frame_from,
        "cited": False,
    }


def _attach_studies(out: dict, days: int, *, raids: bool = False,
                    now: Optional[datetime] = None) -> None:
    """Append the study overlays to every tile in `out`, in place.

    Soft-fails per tile: a name whose frame will not load keeps its real bands
    and simply carries no study lines. A study must never be able to empty a
    tile that the rest of the board built correctly.

    `raids=True` (the daily Support tile only, 2026-09-24) also attaches
    `amd_raids` — every AMD raid on closed bars plus today's provisional read
    — and drops the single `amd_m` marker the numbered circles replace. The
    default path is unchanged."""
    tiles = (out or {}).get("tiles") or []
    if not tiles:
        return
    for t in tiles[:STUDY_MAX_TILES]:
        sym = (t or {}).get("symbol")
        if not sym:
            continue
        try:
            from sepa import prices
            df = _norm_frame(prices.load_prices(str(sym).upper()))
            if df is None or len(df) < 40:
                continue
            # THE VERDICT IS READ ON THE FULL FRAME, BEFORE THE ZOOM CUT.
            #
            # Ajay 2026-09-13: "give me a Kelner base verdict and AMD based
            # verdict of stocks when I check those boxes in the charts as
            # well". A verdict that changes when he moves the zoom dropdown is
            # not a verdict: `days` runs 20..1260 and `amd.LOOKBACK` is 180, so
            # on the 6-month zoom a base that plainly exists on the 1-year
            # chart cannot be reached, and at days=20 both modules return None
            # and the tile would carry no verdict at all with nothing said.
            # The DRAWN overlay still follows the zoom — that is a picture of
            # the window he is looking at — but the sentence does not.
            _attach_verdicts(t, df)
            if raids:
                _attach_amd_raids(t, df, now=now)
            # The CURVE is built from the full frame as well, then aligned to
            # whatever bars the tile actually carries — so the zoom changes how
            # much of the channel is visible, never what the channel was.
            _keltner_curves(t, df)
            has_curve = any((c or {}).get("tone") == "keltner"
                            for c in (t.get("curves") or []))
            if days and len(df) > days:
                df = df.iloc[-int(days):]
            o = _study_overlays(df, days, keltner_lines=not has_curve)
            if raids and t.get("amd_raids"):
                # The numbered raid circles replace the single M; A, D, ✗,
                # the band and the raid line stay.
                o["markers"] = [m for m in o["markers"]
                                if (m or {}).get("kind") != "amd_m"]
            # Never twice (2026-09-14): a 🌀 AMD tile already carries its
            # base band and raid line from the stored row, and ticking any
            # other study box re-ran this on it — two rects at double
            # opacity, two raid lines, two labels.
            if o["bands"]:
                t["bands"] = _dedupe_bands(list(t.get("bands") or []) + o["bands"])
            if o["lines"]:
                t["lines"] = _dedupe_lines(list(t.get("lines") or []) + o["lines"])
            if o.get("markers"):
                t["markers"] = _dedupe_markers(list(t.get("markers") or []) + o["markers"])
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: studies for %s failed: %s", sym, exc)



# ---------------------------------------------------------------------------
# 📈 Golden Cross (2026-12-20) — the 50-day SMA crossing over the 200-day SMA
# ---------------------------------------------------------------------------
def golden_cross_tiles(limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
                       universe: str = "full", themes_first: bool = False,
                       sort: str = DEFAULT_SORT, min_tier: str = DEFAULT_MIN_TIER, *,
                       ctx: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    """📈 Golden Cross — a fresh 50-day over 200-day SMA cross (2026-12-20).

    Ajay 2026-12-20: *"Also can you give me a new page for Golden cross. Where
    50day MA crosses over 200 MA? I need this in chart maps left of Gajjala..
    Even if the cross happened with in a week show me that.."* — then the angle
    (*"Show all, I pick"*), *"In an uptrend"* and *"May be worth showing MAC D
    to be over the zero line? to find the right uptrends?"*. Both filters are
    client-side over the served tiles and start OFF; this serves every listed
    cross with its angle, MACD and 200-day direction printed.

    The universe read is memoised in `chart_maps.golden_cross_tab` by a
    background thread over ONE cached-frames find. This orders it
    (`golden_cross_tab.rank`, the only order — any `?sort=` is coerced to the
    default in `board()`), applies the liquidity floor on the row's 50-bar
    dollar volume, cuts to `limit + BAR_BUFFER`, and makes ONE `_bulk_snaps`
    over that pool (handed to `board()` through `ctx`) plus — at any window up
    to `DEEP_BARS_FROM` — ONE `_burst_frames` find over the same pool, handed
    through `_finish(frames=…)` as the ONLY bar source: no per-name price
    load, so a cache doc past the TTL is still drawn from the cached closed
    bars with no provider fetch and no write. A deeper window hands no frames
    and takes the standard deep-frame path, as on every other tab.

    Memo rows are never mutated (every tile is built from a deep copy) and the
    memo's counts dict is copied before the request's counts are added.
    Display only — WRITES NOTHING; nothing here gates a scan, pushes a phone,
    sizes a position or enters a lane.
    """
    import copy
    from chart_maps import golden_cross_tab as GC

    now_et = (now or datetime.now(ET)).astimezone(ET)
    got = GC.cached_or_warm(universe, now=now_et)
    if got["state"] == "warming":
        return {"tiles": [], "warming": True, "note": GC.warming_note(),
                GC.BLOCK_KEY: GC.warming_block(now=now_et)}
    if got["state"] == "error":
        reason = got.get("reason")
        return {"tiles": [], "note": GC.error_note(reason),
                GC.BLOCK_KEY: GC.error_block(reason, now=now_et)}
    entry = got["entry"]                                    # READ-ONLY (the memo's)
    rows = GC.rank(entry)

    # 1 — the liquidity floor first, on the row's own 50-bar close x volume
    # (the Doji Sweep counting: `no_turnover` is the floor-on, no-read part)
    floor_on = LIQ_TIERS.get(min_tier, LIQ_TIERS[DEFAULT_MIN_TIER]) > 0
    kept, no_turnover, dropped_thin = [], 0, 0
    for r in rows:
        m = {"avg_turnover": r.get("adv50")}
        if not passes_liquidity(m.get("avg_turnover"), min_tier):
            dropped_thin += 1
            no_turnover += int(floor_on and m.get("avg_turnover") is None)
            continue
        kept.append((r, m))

    # 2 — the pool, deep-copied, and the tile skeletons
    pool = [(copy.deepcopy(r), m) for r, m in kept[:limit + BAR_BUFFER]]
    tiles = []
    for i, (r, m) in enumerate(pool):
        sym = r["symbol"]
        tiles.append({"symbol": sym, "theme": _theme(sym), "href": _href(sym),
                      "last_close": r["close"], "bars": [], "bands": [], "lines": [],
                      "markers": GC.tile_markers(r), "badges": GC.tile_badges(r),
                      "stats": GC.tile_stats(r), "why": GC.why_text(r),
                      GC.TILE_KEY: GC.tile_block(r),
                      **published_metrics(m), "_m": dict(m),
                      "_score": float(len(pool) - i),
                      "_bars": {"extra_ma": GC.EXTRA_MA}})

    # 3 — ONE snapshot over the pool; ONE cached-frames find over the same pool
    # as the only bar source (windows up to DEEP_BARS_FROM)
    syms = [t["symbol"] for t in tiles]
    raw = _bulk_snaps(syms)
    if ctx is not None:
        ctx.update(snaps=raw, now=now_et)
    frames = _burst_frames(syms) if days <= DEEP_BARS_FROM else None

    out, meta = _finish(tiles, limit, themes_first, days, DEFAULT_SORT,
                        min_tier=min_tier, snaps=raw, frames=frames)
    for t in out:
        t["name"] = _name_for(t["symbol"])
    counts = dict(entry.get("counts") or {})                # never the memo's own dict
    counts.update(listed=len(kept), no_turnover=no_turnover,
                  dropped_thin=dropped_thin - no_turnover + int(meta["dropped_thin"]),
                  shown=len(out), cut=max(0, len(kept) - limit),
                  not_drawn=max(0, min(len(kept), limit) - len(out)),
                  **GC.cohort_counts([r for r, _ in kept]))
    tier_label = _tier_label(min_tier)
    from rotation.api import _scrub                         # lazy: the house NaN scrub
    for t in out:
        if isinstance(t.get(GC.TILE_KEY), dict):
            t[GC.TILE_KEY] = _scrub(t[GC.TILE_KEY])
        # `_frame_to_bars` serves `float(volume or 0.0)`, and a NaN volume is
        # truthy, so a cached NaN reaches the bar as NaN (the route does not
        # scrub). On this tab: NaN -> None, and a missing volume is 0.0 — the
        # same "no volume" `_frame_to_bars` already serves.
        t["bars"] = [b if _num(b.get("v")) is not None else {**b, "v": 0.0}
                     for b in _scrub(t.get("bars") or [])]
    block = _scrub(GC.ready_block(counts, entry=entry, min_tier_label=tier_label))
    return {"tiles": out, "matched": len(kept),
            "sort_unavailable": meta.get("sort_unavailable"),
            "note": None if out else GC.empty_note(counts, as_of=entry.get("as_of"),
                                                   min_tier_label=tier_label),
            GC.BLOCK_KEY: block}


def board(tab: str = "vcp", limit: int = LIMIT_DEFAULT, days: int = BARS_DEFAULT,
          universe: str = "full", themes_first: bool = THEMES_FIRST_DEFAULT,
          pattern: Optional[str] = None, source: str = "pattern",
          minervini_only: bool = False, sort: str = DEFAULT_SORT,
          min_tier: Optional[str] = None, level: str = "all",
          touching_only: bool = False, phase: str = "",
          target: str = "zone", bias: str = "all", micro: str = "60m",
          min_room: Optional[float] = None, studies: bool = False,
          levels: str = "all", grades: Optional[str] = None,
          flight: Optional[str] = None, dm: Optional[str] = None,
          dm_mode: Optional[str] = None, uv: Optional[str] = None,
          res: Optional[str] = None, res_mode: Optional[str] = None,
          depth: Optional[str] = None, hb: Optional[str] = None,
          hb_mode: Optional[str] = None, hb_all: bool = False,
          hb_dir: Optional[str] = None, dj: Optional[str] = None,
          dj_body: Optional[str] = None) -> dict:
    """One tab's tiles. Never scans; reads caches and the pattern ledger.

    `studies` (2026-09-12) appends the AMD / Fibonacci / mean-reversion
    overlays. DEFAULT FALSE: they are uncited, unmeasured, off in the UI by
    default, and every tab's tile contract asserts the exact bands it builds.

    `levels` (2026-09-16) reaches ONLY the deep_demand tab — the arrival
    levels to keep, "all" or a comma list ("3,4"). Every other tab ignores it
    and carries no level keys. NOT the gabbar tab's `level` (singular), which
    is a band TYPE (aggressive / conservative 1 / conservative 2) and is
    untouched by this.

    `min_room` (2026-09-05) reaches ONLY the room-gated tabs — zones,
    deep_demand, quick_bounce and (2026-09-06) breaking — the room floor on
    the live print (None = the house default, 0 = off). Every other tab
    ignores it and carries no room keys.

    `dm` (2026-09-29) reaches ONLY the dual_momentum tab — the 🌀 / 📍 / 🔑
    filter boxes, a comma list "amd,zone,level" (unknown tokens ignored), and
    `dm_mode` how they combine: "all" = every ticked box, anything else = ANY
    (the default). Every other tab ignores both and carries no `dm_filter` keys.

    `res` (2026-09-30) reaches ONLY the resiliency tab — the 🛡️ / 📈 / 🌅
    boxes, a comma list "t1,t2,eod,pre" (unknown tokens ignored), and
    `res_mode` how they combine: "all" = every ticked box, anything else = ANY
    (the default, the `dm` machinery). Every other tab ignores both and carries
    no `res_filter` keys.

    `depth` (2026-10-02) reaches ONLY the 📉 fallen tab — the depth view
    "40" | "50" | "60" | "70" over the listed names (`fallen_tab.parse_depth`:
    anything else serves the default, never below the threshold). Every other
    tab ignores it.

    `hb` (2026-10-14) reaches ONLY the 🎢 high_beta tab — the boxes, a comma
    list "b15,b20,top20,qqq,d5" (unknown tokens ignored), and `hb_mode` how
    they combine: "all" = every ticked box, anything else = ANY (the default,
    the `dm` machinery). `hb_all` (`is True` only) lists the green and unread
    names too; the default view is the red names (his ask: "all down today").
    Every other tab ignores all three.

    `hb_dir` (2026-10-14 b) reaches ONLY the 🎢 high_beta tab — the direction
    of the active header sort, "asc" | "desc"; None (the default) or junk =
    that column's own first direction. Ajay 2026-10-14: "Can you add sort
    function on the headers and also 5 day and 21 days columns to show how they
    were reacting in price like hot sectors ...". Every other tab ignores it.

    `dj` / `dj_body` (2026-10-16) reach ONLY the 🕯️ doji_sweep tab — `dj` the
    chips, a comma list "w52_40,w52_60,w52_70,ath_60,mas,reclaimed" (unknown
    tokens ignored; every ticked chip must pass — Ajay 2026-10-16: "Yes, any
    read; chips narrow"), `dj_body` the doji body view "5" (default) | "10"
    (anything else serves the default). Ajay 2026-10-16: "create me a new tab
    for Doji candle after a sweep. For any stocks after a down trend. May be
    from all chart maps especially on the 60% 70% down stocks". Every other tab
    ignores both.

    `uv` (2026-09-29) reaches ONLY the undervalue tab — `peers` = the 🏷️
    vs-peers view, anything else = the 💎 view (default, unchanged). Every
    other tab ignores it and carries no `undervalue_view` key.

    `source` splits the winners tab (Ajay 2026-08-16): "pattern" is the
    chart-pattern ledger, "zone" is the demand-zone re-entry backtest.
    `minervini_only` narrows the pattern winners to those that were SEPA
    qualifiers at observation time.
    """
    min_tier = min_tier or default_min_tier(tab)       # None -> the tab's own default (🎢 = "any")
    t = tab if tab in TABS else TABS[0]
    limit = max(1, min(int(limit or LIMIT_DEFAULT), LIMIT_MAX))
    days = max(BARS_FLOOR, min(int(days or BARS_DEFAULT), BARS_MAX))
    src = source if source in ("pattern", "zone") else "pattern"
    # An unknown sort falls back to the default rather than erroring: a stale
    # bookmark should show the board, not a 422.
    # 📍 `nearest_demand` is a TAB-SCOPED key (🏎️ Dual Momentum, 2026-09-29):
    # offered and honoured there only; on every other tab it is an unknown
    # sort and falls back like any stale bookmark. The 💰 `market_cap` /
    # `market_cap_asc` keys (same day) are tab-scoped the same way
    # (`dual_momentum_tab.TAB_SORTS`).
    from chart_maps import dual_momentum_tab as _DMT
    # ↘️ `slipping` is the 🏔️ ATH tab's tab-scoped key (2026-09-29), the same
    # precedent: honoured there only, an unknown sort everywhere else.
    from chart_maps import ath_tab as _ATH
    # 🛡️ `res_t2` / `res_down` / `res_today` are the Resiliency tab's (2026-09-30),
    # the same precedent.
    from chart_maps import resiliency_tab as _RES
    # 📉 `fallen_depth` / `fallen_sales` (+ the 💰 cap keys) are the Down 40%+
    # tab's (2026-10-02), the same precedent.
    from chart_maps import fallen_tab as _FAL
    # 🔻 `drop10_now` / `drop10_reclaim` / `drop10_rvol` are the Down 10%+
    # today tab's (2026-10-05), the same precedent.
    from chart_maps import drop10_tab as _D10
    # 🎢 `hb_swing` / `hb_drop` / `hb_vol` are the High Beta tab's (2026-10-14),
    # the same precedent; since 2026-10-14 b `_HB.TAB_SORTS` also holds one key
    # per sortable table column (the header sorts).
    from chart_maps import high_beta_tab as _HB
    # 🕯️ doji_test / doji_ath are the Doji Sweep tab's (2026-10-16), the same precedent.
    from chart_maps import doji_sweep_tab as _DJ
    srt = sort if (sort in SORTS
                   or (t == "dual_momentum" and sort in _DMT.TAB_SORTS)
                   or (t == "ath" and sort == _ATH.SORT_SLIPPING)
                   or (t == "resiliency" and sort in _RES.TAB_SORTS)
                   or (t == "fallen" and sort in _FAL.TAB_SORTS)
                   or (t == "drop10" and sort in _D10.TAB_SORTS)
                   or (t == "high_beta" and sort in _HB.TAB_SORTS)
                   or (t == "doji_sweep" and sort in _DJ.TAB_SORTS)) else DEFAULT_SORT
    if t == "resiliency" and srt not in _RES.TAB_SORTS:
        # only the tab's own five served orders (the ATH precedent: no generic
        # metric sort is offered, so none may silently reorder the board)
        srt = DEFAULT_SORT
    if t == "fallen" and srt not in _FAL.TAB_SORTS:
        # only the tab's own five served orders (the resiliency precedent)
        srt = DEFAULT_SORT
    if t == "drop10" and srt not in _D10.TAB_SORTS:
        # only the tab's own four served orders (the resiliency precedent)
        srt = DEFAULT_SORT
    if t == "doji_sweep" and srt not in _DJ.TAB_SORTS:
        # only the tab's own three served orders (the resiliency precedent)
        srt = DEFAULT_SORT
    if t == "golden_cross":
        # 📈 one served order — newest cross, then steepest
        # (golden_cross_tab.rank): every ?sort= is coerced to the default
        srt = DEFAULT_SORT
    if t == "high_beta":
        # only the tab's own orders (the three presets + the header sorts,
        # 2026-10-14 b); `default` resolves to β × today's drop and the served
        # `sort` is that explicit key
        srt = _HB.resolve_sort(srt)
    tier = min_tier if min_tier in LIQ_TIERS else DEFAULT_MIN_TIER

    # Out-of-band slot for a builder that already fetched the raw live rows for
    # its pool. A dict THIS call owns — never a module slot: board() runs in
    # asyncio.to_thread and two concurrent requests would clobber it.
    _ctx: dict = {}

    if t == "earnings":
        out = earnings_tiles(limit, days)
    elif t == "ipo":
        out = ipo_tiles(limit, days, themes_first, tier)
    elif t == "key_levels":
        out = key_level_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx)
    elif t == "dual_momentum":
        out = dual_momentum_tiles(limit, days, themes_first, srt, tier, ctx=_ctx,
                                  dm_filters=dm if isinstance(dm, str) else None,
                                  dm_mode=dm_mode if isinstance(dm_mode, str) else None)
    elif t == "ath":
        out = ath_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx)
    elif t == "resiliency":
        out = resiliency_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx,
                               res_filters=res if isinstance(res, str) else None,
                               res_mode=res_mode if isinstance(res_mode, str) else None)
    elif t == "fallen":
        out = fallen_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx,
                           depth=depth if isinstance(depth, str) else None)
    elif t == "drop10":
        out = drop10_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx)
    elif t == "high_beta":
        out = high_beta_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx,
                              hb_filters=hb if isinstance(hb, str) else None,
                              hb_mode=hb_mode if isinstance(hb_mode, str) else None,
                              hb_all=hb_all is True,
                              hb_dir=hb_dir if isinstance(hb_dir, str) else None)
    elif t == "doji_sweep":
        out = doji_sweep_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx,
                               dj=dj if isinstance(dj, str) else None,
                               dj_body=dj_body if isinstance(dj_body, str) else None)
    elif t == "golden_cross":
        out = golden_cross_tiles(limit, days, universe, themes_first, srt, tier, ctx=_ctx)
    elif t == "zones":
        # Phase normalisation: the demand boards' default moment is "reached"
        # (their population IS the reached set), while the lens tabs below
        # default to "all" (their population is a screen the lens narrows).
        # An empty phase means "the tab's own default" so URLs from before any
        # of this behave identically on every tab.
        out = zone_tiles(limit, days, universe, themes_first, srt, tier,
                         phase=(phase or "reached"), target=target,
                         min_room=min_room)
    elif t == "supply":
        out = supply_tiles(limit, days, universe, themes_first, srt, tier)
    elif t == "ict":
        out = ict_tiles(limit, days, themes_first, srt, tier,
                        bias=bias if isinstance(bias, str) else "all",
                        micro=micro if isinstance(micro, str) else "60m")
    elif t in ("keltner", "amd"):
        out = turning_bullish_tiles(t, limit, days, themes_first, tier,
                                    sort=srt, grades=grades, flight=flight,
                                    ctx=_ctx)
    elif t == "topping":
        out = topping_tiles(limit, days, themes_first, srt, tier)
    elif t == "deep_demand":
        out = deep_demand_tiles(limit, days, universe, themes_first, srt, tier,
                                phase=(phase or "reached"), min_room=min_room,
                                levels=levels if isinstance(levels, str) else "all")
    elif t == "quick_bounce":
        out = quick_bounce_tiles(limit, days, themes_first, srt, tier, min_room=min_room)
    elif t == "breaking":
        out = breaking_tiles(limit, days, themes_first, srt, tier, min_room=min_room)
    elif t == "undervalue":
        from chart_maps import undervalue_peers as _UVP
        _uv = _UVP.parse_view(uv)
        if _uv == _UVP.VIEW_PEERS:
            out = undervalue_peer_tiles(limit, days, themes_first, srt, tier,
                                        phase=(phase or "all"))
        else:
            out = undervalue_tiles(limit, days, themes_first, srt, tier,
                                   phase=(phase or "all"))
        out["undervalue_view"] = _UVP.view_block(_uv, out.pop("_uvp_entry", None))
    elif t == "gabbar":
        out = gabbar_tiles(limit, days, themes_first, srt, tier,
                           level=level if isinstance(level, str) else "all",
                           touching_only=touching_only is True,
                           phase=(phase or "all"))
    elif t == "zero_dte":
        out = zero_dte_tiles(limit, days)
    elif t == "winners":
        if src == "zone":
            out = zone_winner_tiles(limit, days=min(days, 90))
        else:
            out = winner_tiles(limit, days=min(days, 90), pattern=pattern,
                               minervini_only=bool(minervini_only))
        out["source"] = src
    else:
        out = vcp_tiles(limit, days, themes_first, sort=srt, min_tier=tier)

    # Computed ONLY when asked. Two reasons, and the first is the real one:
    # every existing tile contract asserts the exact bands its tab produces,
    # and silently appending an uncited study band to all of them would have
    # weakened seven real tests into "contains at least". The second is cost —
    # they are OFF by default in the UI, so computing three studies for sixty
    # tiles on every board load would be pure waste. The frontend asks for them
    # when, and only when, one of the three checkboxes is on.
    #
    # `is True`, NOT truthiness. FastAPI resolves `Query(...)` defaults at
    # REQUEST time, so every direct in-container call — the smoke-test path
    # this repo uses constantly — hands `board()` a Query OBJECT, which is
    # truthy. `api.py` coerces at its own call site and the support endpoint
    # coerces inline; this was the one door left open, and through it every
    # container measurement silently ran with studies ON. The same bug shipped
    # twice on the demand board (2026-08-14).
    if studies is True:
        _attach_studies(out, days)
    out["tab"] = t
    # 🗂️ Tab membership snapshot (Ajay 2026-10-12, #8): ONE upsert of this
    # tab's served symbols, only for the DEFAULT page request (the rule lives
    # in `chart_maps/membership.is_default_request`, read off this signature).
    # Every parameter is passed by name; a failure never breaks the board.
    try:
        from chart_maps import membership as _MB
        _MB.record_board(t, out, request={
            "tab": tab, "limit": limit, "days": days, "universe": universe,
            "themes_first": themes_first, "pattern": pattern, "source": source,
            "minervini_only": minervini_only, "sort": sort,
            "min_tier": min_tier, "level": level,
            "touching_only": touching_only, "phase": phase, "target": target,
            "bias": bias, "micro": micro, "min_room": min_room,
            "studies": studies, "levels": levels, "grades": grades,
            "flight": flight, "dm": dm, "dm_mode": dm_mode, "uv": uv,
            "res": res, "res_mode": res_mode, "depth": depth,
            "hb": hb, "hb_mode": hb_mode, "hb_all": hb_all, "hb_dir": hb_dir,
            "dj": dj, "dj_body": dj_body})
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart maps: membership snapshot skipped: %s", exc)
    out["count"] = len(out.get("tiles") or [])
    # Say so in the payload: these are studies, not signals, and the frontend
    # prints the note under the ledger rather than leaving it to the docstring.
    out["studies"] = {
        "families": ["amd", "fib", "meanrev", "keltner"],
        "cited": False,
        "note": ("AMD, Fibonacci, mean reversion and Keltner are chart "
                 "conventions — "
                 "uncited, never measured forward, and they gate nothing. "
                 "Off by default."),
    }
    # The winners tabs read a ledger, not a scan, so they carry no live volume
    # to sort by. Say so rather than offering a control that silently does
    # nothing.
    # 0DTE joins the ledger tabs here: it reads live option chains, not the
    # equity scan, so there is no share volume to sort by and no dollar-volume
    # floor to apply. Offering either control would be a switch that does
    # nothing — the same reason `winners` and `earnings` are fixed.
    _fixed = t in ("winners", "earnings", "zero_dte")
    out["sort"] = DEFAULT_SORT if _fixed else srt
    out["sorts"] = [] if _fixed else [{"key": k, "label": v}
                                              for k, v in SORTS.items()]
    if t == "key_levels":
        # "⭐ Best setup first" is false on this tab: its default is a distance.
        from chart_maps import key_levels_tab as _KLT
        out["sorts"] = [{**s, "label": _KLT.DEFAULT_SORT_LABEL} if s["key"] == DEFAULT_SORT
                        else s for s in out["sorts"]]
    if t == "dual_momentum":
        # The 🏎️ / 📍 toggle is these two served keys: the page's own rank
        # (relabelled — "⭐ Best setup first" is false here) and, right after
        # it, the tab-scoped nearest-demand order.
        _dm_sorts = []
        for s in out["sorts"]:
            if s["key"] == DEFAULT_SORT:
                _dm_sorts.append({**s, "label": _DMT.DEFAULT_SORT_LABEL})
                _dm_sorts.append({"key": _DMT.SORT_NEAREST_DEMAND,
                                  "label": _DMT.NEAREST_SORT_LABEL})
                # 💰 both directions, served so the toggle's labels are served
                _dm_sorts.append({"key": _DMT.SORT_MARKET_CAP,
                                  "label": _DMT.MARKET_CAP_LABEL})
                _dm_sorts.append({"key": _DMT.SORT_MARKET_CAP_ASC,
                                  "label": _DMT.MARKET_CAP_ASC_LABEL})
            else:
                _dm_sorts.append(s)
        out["sorts"] = _dm_sorts
    if t == "ath":
        # The 🏔️ / ↘️ toggle is exactly these two served keys: no metric sort
        # is offered, so none can silently flip ↘️ Slipping back to 🏔️ At ATH.
        out["sorts"] = [{"key": DEFAULT_SORT, "label": _ATH.AT_ATH_LABEL},
                        {"key": _ATH.SORT_SLIPPING, "label": _ATH.SLIPPING_LABEL}]
    if t == "resiliency":
        # 🛡️ default (resolved) / 📅 / 🛡️ T1 / T2 / SPY-down / 🚀 — exactly these six
        # served keys (the ATH precedent: no generic metric sort on this tab); the
        # served `sort` is the key `default` resolved to (2026-10-07).
        out["sorts"] = out.pop("res_sorts", None) or _RES.served_sorts()
        out["sort"] = out.pop("res_sort", None) or srt
    if t == "fallen":
        # 📋 / 📉 / 📈 / 💰 — exactly these five served keys.
        out["sorts"] = _FAL.served_sorts()
    if t == "drop10":
        # 🔻 / 📉 / 🔄 / 📊 — exactly these four served keys.
        out["sorts"] = _D10.served_sorts()
    if t == "high_beta":
        # 🎢 / 📉 / 🌊 — exactly these three served keys (the preset buttons; the
        # header sorts are served on `high_beta_board.table`, 2026-10-14 b).
        out["sorts"] = _HB.served_sorts()
    if t == "doji_sweep":
        # 🕯️ / 📏 / 🏔️ — exactly these three served keys.
        out["sorts"] = _DJ.served_sorts()
    if t == "golden_cross":
        # 📈 exactly the one served key (newest cross, then steepest). Imported
        # here, not at the top of board(), so no other tab depends on it.
        from chart_maps import golden_cross_tab as _GC
        out["sorts"] = _GC.served_sorts()
    # The winners tabs read a ledger and are not liquidity-filtered — saying
    # "any" there is honest; pretending a floor applied would not be.
    out["min_tier"] = "any" if _fixed else tier
    out["tiers"] = [] if _fixed else [
        {"key": "deep", "label": f"Deep · ≥${int(LIQ_DEEP_USD/1e6)}M/day"},
        {"key": "ok", "label": f"Tradeable · ≥${int(LIQ_OK_USD/1e6)}M/day"},
        {"key": "thin", "label": f"Thin · ≥${int(LIQ_THIN_USD/1e6)}M/day"},
        {"key": "any", "label": "No floor (shows illiquid names)"},
    ]
    out["tape_sorts"] = list(TAPE_SORTS)
    # A tab that states its OWN limits keeps them. The Into Supply board is a
    # caution flag, not a study board, and the generic line would have
    # overwritten the sentence that says it is not a short signal.
    out["disclaimer"] = out.get("disclaimer") or DISCLAIMER
    # The 🧨 chip on the three tabs that never reach `_finish` (winners,
    # earnings, zero_dte read ledgers, not the scan). They keep `sorts: []` —
    # there is no live volume to rank by there and the ordering is the return
    # leg / the print date / the gamma — but the chip is a READ, not a
    # ranking, so withholding it would be withholding information rather than
    # avoiding a control that does nothing. A no-op (and no Mongo query) for
    # every tab that already attached it.
    attach_explosive(out.get("tiles") or [])
    # 🔀 The 9/21 EMA blinker (2026-11-15), every tab, after the cut — the bars
    # exist only now. The live daily bar is dropped inside (critique C1).
    _ema_blink_board(out)
    # The banner prose that goes with the chip, once per payload — the same
    # dict `bounce_room.api_payload` puts on the non-tile boards, so the tile
    # tabs' `CmBoard.study` slot leads with the measured verdict instead of
    # rendering an empty banner. Every word and every number in it is built by
    # the read's own module; none is typed here or in the TSX.
    try:
        from supply_demand import explosive as _explosive
        out["explosive_study"] = _explosive.measured_verdict()
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: explosive verdict unavailable: %s", exc)
        out["explosive_study"] = None
    # ONE live fan-out for the shown tiles, shared by the two overlays below
    # (2026-09-15). Both want the same snapshot row, and two calls would be two
    # prices for one name inside one payload.
    _tiles = out.get("tiles") or []
    # The turning-bullish builders already fetched the raw snapshot for their
    # whole pool; reshaping those rows is the same answer without a second
    # fan-out (and without two prices for one name inside one payload).
    _raw = _ctx.get("snaps")
    _live = _live_from_snaps(_tiles, _raw) if _raw is not None else _live_snapshot(_tiles)
    # Extended hours on every tab (Ajay 2026-09-08, ORCL): the `now` line
    # moves to the live print and says which tape it came from.
    attach_live_now(_tiles, out, live=_live)
    # 🎯 ENTERABLE (2026-09-15), AFTER the live overlay and on the same
    # snapshot: the read keys on the LIVE print and the session low, not on
    # yesterday's close. Not in `_finish` — that runs before the sort and
    # before the limit cut, where no live print exists yet, so the read (and
    # the count line the page prints) covers the tiles actually shown.
    try:
        from supply_demand import enterable as _enterable
        _kind = _enterable.KIND_BY_TAB.get(t, _enterable.KIND_NA)
        attach_enterable(_tiles, kind=_kind, live=_live)
        out["enterable_kind"] = _kind
        out["enterable_study"] = _enterable.measured_verdict()
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: enterable unavailable: %s", exc)
        out["enterable_kind"] = None
        out["enterable_study"] = None
    # 🪜 BAND STRUCTURE (2026-09-16), AFTER the live overlay and on the same
    # snapshot, for the same reason the 🎯 read is: the ceiling distance and
    # the floor distance are measured FROM the print, and yesterday's close is
    # not the print. It is attached on every request (the stat renders on every
    # tab) and it ORDERS only when the dropdown asked for it.
    #
    # ORDERING AFTER THE CUT, said out loud. `_finish` already sorted and cut
    # the board to `limit` on the default order, so this ranks the tiles the
    # page is showing rather than the universe behind it — `BOARD_SCOPE_NOTE`
    # goes back with the payload instead of letting "thin ceiling first" quietly
    # mean "thin ceiling first among the default top N".
    #
    # THE BANNER IS SET FIRST, and the attach only runs if it landed. Both
    # statements used to sit in ONE try in the other order, so a raise from
    # `measured_verdict()` left every tile carrying the read — the chip
    # renders — and the payload with no verdict: a read nobody has a study for,
    # wearing a validated face on an error path.
    # THE CHIP MAY NEVER OUTLIVE ITS BANNER.
    # `chart_maps/api.py` was reordered for exactly this on the Support tab
    # (critique m3); the tile grid — the 8 tabs that actually carry the 🪜
    # ordering — was not (critique M4, 2026-09-16).
    try:
        from supply_demand import band_structure as _bs
        from supply_demand import enterable as _en
        _bs_kind = _bs.kind_for_tab(t)
        out["band_structure_study"] = _bs.measured_verdict()
        out["band_structure_kind"] = _bs_kind
        # DON'T OFFER A CONTROL THAT SAYS "not applicable" WHEN PICKED. The
        # `sorts` list above is the whole `SORTS` dict for every non-ledger
        # tab, so the 🪜 entry was offered on `vcp` / `topping` / `undervalue`
        # — n/a tabs that carry no read at all and answer
        # `band_structure_sort_na()` if it is chosen. Same rule the three
        # ledger tabs are held to a few lines up (critique m1).
        if _bs_kind == _en.KIND_NA:
            out["sorts"] = [s for s in (out.get("sorts") or [])
                            if s.get("key") != "band_structure"]
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: band structure verdict unavailable: %s", exc)
        out["band_structure_kind"] = None
        out["band_structure_study"] = None
    else:
        try:
            attach_band_structure(_tiles, kind=_bs_kind, live=_live)
            # 🪜 COVERAGE, said out loud on the tile path too (critique J2).
            # The row boards have said "no band read for these names" since the
            # read shipped; a tile grid where not one name came back with one
            # said nothing at all unless the 🪜 sort happened to be picked.
            out["band_structure_coverage"] = band_structure_coverage(
                _tiles, kind=_bs_kind)
            # `out["sort"]`, not the raw request: the three ledger tabs pin
            # their own order (`_fixed` above) and offer no dropdown, so an
            # explicit ?sort= on them must not silently reorder a fixed board.
            if out.get("sort") == "band_structure":
                note = _band_structure_sort(_tiles, kind=_bs_kind)
                out["sort_unavailable"] = note or out.get("sort_unavailable")
                out["band_structure_scope"] = None if note else _bs.BOARD_SCOPE_NOTE
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: band structure unavailable: %s", exc)
    # ⚡ MOMENTUM BURST (2026-09-24), LAST and on the same snapshot: the read
    # keys on the live print and the session low. It reorders and hides
    # nothing — the page pins client-side — and costs ONE cached-frames read.
    # 🔑 KEY LEVELS (2026-09-25) share that ONE cached-frames read, so the
    # frames are fetched here once and handed to both. ICT tiles get no key
    # levels (they draw their own `key low/high`), so there the burst read
    # keeps fetching its own frames exactly as before.
    _frames = None
    if t != "ict":
        try:
            _frames = _burst_frames([x.get("symbol") for x in _tiles
                                     if isinstance(x, dict)])
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: shared cached frames unavailable: %s", exc)
            _frames = {}
    try:
        attach_burst(_tiles, out, live=_live, session=out.get("tape_session"),
                     frames=_frames)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: momentum burst unavailable: %s", exc)
    # 🔑 KEY LEVELS, after ⚡ and in their own try: display only — the lines,
    # the PRICE chip and the ▸ more line; nothing sorts, hides or gates on them.
    # The 🔑 Key Levels tab draws 2 each way and hands its OWN clock and
    # first-seen read (`_ctx`), so its badge and its drawn line agree; every
    # other tab passes None (the grid cap, its own clock, its own read).
    _kl_per_side = None
    if t == "key_levels":
        from chart_maps import key_levels_tab as _KLT
        _kl_per_side = _KLT.DRAW_PER_SIDE
    if t != "ict":
        try:
            attach_key_levels(_tiles, out, live=_live, frames=_frames, per_side=_kl_per_side, now=_ctx.get("now"), first_seen=_ctx.get("first_seen"))
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: key levels unavailable: %s", exc)
    return out


# ---------------------------------------------------------------------------
# 🔑 Key levels (2026-09-25) — prior day / week / month / 52-week RTH highs and
# lows, frozen at their period's close; only the break read is live. Every
# rule, number and word lives in `supply_demand.key_levels`; this is only the
# plumbing that hands it the board's ONE live map and ONE cached-frames read.
# DISPLAY ONLY: nothing here reorders, hides, pushes or enters.
# ---------------------------------------------------------------------------
def attach_key_levels(tiles: list, out: Optional[dict] = None, *, live: Optional[dict],
                      frames: Optional[dict] = None, frame: str = "daily",
                      per_side: Optional[int] = None, now: Optional[datetime] = None,
                      first_seen: Optional[dict] = None) -> dict:
    """Fill `tile['key_levels']` and append the 🔑 lines on every tile.

    Idempotent: the `key` / `key_broken` lines and the block are stripped and
    recomputed. `live` None means `{}` — never fetched here. `frames` None ->
    ONE `_burst_frames` over the tiles. `first_seen` None -> ONE
    `read_first_seen` for the session. A per-tile failure leaves that tile
    WITHOUT `key_levels` (and without key lines); the rest still read.
    Sets `out['key_levels_rule']`. Returns {tiles, lines, chips, stale}."""
    from supply_demand import key_levels as KL
    tiles = [t for t in (tiles if isinstance(tiles, list) else []) if isinstance(t, dict)]
    live = live if isinstance(live, dict) else {}
    per_side = KL.GRID_PER_SIDE if per_side is None else int(per_side)
    now_et = (now or datetime.now(ET)).astimezone(ET)
    stats = {"tiles": 0, "lines": 0, "chips": 0, "stale": 0}
    key_tones = (KL.TONE, KL.TONE_BROKEN)
    for t in tiles:
        t.pop("key_levels", None)
        if isinstance(t.get("lines"), list):
            t["lines"] = [ln for ln in t["lines"]
                          if not (isinstance(ln, dict) and ln.get("tone") in key_tones)]
    if out is not None:
        out["key_levels_rule"] = KL.rule_text()
    if not tiles:
        return stats
    if frames is None:
        frames = _burst_frames([t.get("symbol") for t in tiles])
    frames = frames if isinstance(frames, dict) else {}
    if first_seen is None:
        first_seen = KL.read_first_seen(KL.levels_session(now_et).isoformat())
    for t in tiles:
        sym = str(t.get("symbol") or "").strip().upper()
        if not sym:
            continue
        try:
            block, lines = KL.tile_block(
                sym, frames.get(sym), frame=frame, row=KL.row_from_live(live.get(sym)),
                now=now_et, per_side=per_side, bars=t.get("bars"), first_seen=first_seen,
                existing_lines=[ln for ln in (t.get("lines") or []) if isinstance(ln, dict)])
        except Exception as exc:                                # noqa: BLE001
            log.debug("chart-maps: key levels %s failed: %s", sym, exc)
            continue
        t["key_levels"] = block
        if lines:
            if not isinstance(t.get("lines"), list):
                t["lines"] = []
            t["lines"].extend(lines)
        stats["tiles"] += 1
        stats["lines"] += len(lines)
        stats["chips"] += int(bool(block.get("chip")))
        stats["stale"] += int(bool(block.get("stale_note")))
    return stats


def now_label(label, session) -> str:
    """The `now` line's label once the live print replaces it: tagged with the
    session outside RTH ('now · pre' / 'now · AH'), unchanged in RTH and for
    lines that carry their own wording (the Breaking tile's LAST · PRE)."""
    base = str(label or "now")
    if base != "now" or session not in ("premarket", "afterhours"):
        return base
    return "now · pre" if session == "premarket" else "now · AH"


def attach_live_now(tiles: list, out: Optional[dict] = None, *, live: Optional[dict] = None,
                    now: Optional[datetime] = None) -> dict:
    """Move every tile's `now`-toned line to the LIVE print and tag it with the
    session the print came from. Ajay 2026-09-08 (ORCL): the ticker page read
    $166.73 pre-market while the Support tile's `now` sat on the $158.78
    close — every board tab drew its price line off the scan row. One
    bulk_live_prices call for the shown tiles (`live` injectable for tests);
    the print is the last trade (pre-market / after-hours included, the same
    field the demand boards' room gate reads), tagged only when it is stamped
    TODAY outside RTH. A tile with NO now line (the demand / VCP boards price
    the print in `why` and let the candle be the marker) gets one only for an
    extended-hours print — the pre-market bar is a flat one-print bar the eye
    misses, so the line is the read; in RTH those tiles keep their look. Any
    failure leaves every tile as it was — a tape outage never blanks a board.
    Mutates in place; records `tape_session` (the clock now) on `out` and
    returns {moved, tagged, added}."""
    from supply_demand import zone_edge as ZE
    stats = {"moved": 0, "tagged": 0, "added": 0}
    syms = sorted({str(t.get("symbol") or "").upper() for t in tiles if t.get("symbol")})
    if out is not None and "tape_session" not in out:
        try:
            out["tape_session"] = ZE.session_state(now)
        except Exception:                                      # pragma: no cover
            out["tape_session"] = None
    if not syms:
        return stats
    if live is None:
        try:
            from sepa import prices as _p
            live = _p.bulk_live_prices(syms) or {}
        except Exception as exc:
            log.debug("chart maps: live prices unavailable for the now line: %s", exc)
            return stats
    from sepa import prices as _p
    today = (now or datetime.now(ET)).astimezone(ET).date().isoformat()
    for t in tiles:
        snap = (live or {}).get(str(t.get("symbol") or "").upper())
        if not snap:
            continue
        px = _snapshot_print(snap)
        if px is None:
            continue
        ep = _p.extended_print(snap) if hasattr(_p, "extended_print") else None
        sess = None
        if ep and ep.get("date") == today and ep.get("session") in ("premarket", "afterhours"):
            sess = ep["session"]
        hit = False
        for ln in t.get("lines") or []:
            if isinstance(ln, dict) and ln.get("tone") == "now":
                if abs(float(ln.get("price") or 0) - float(px)) > 1e-9:
                    ln["price"] = round(float(px), 4)
                    stats["moved"] += 1
                if sess:
                    ln["label"] = now_label(ln.get("label"), sess)
                hit = True
        if not hit and sess and isinstance(t.get("lines"), list):
            t["lines"].append({"price": round(float(px), 4), "label": now_label("now", sess),
                               "tone": "now"})
            stats["added"] += 1
            hit = True
        if hit:
            t["live_price"] = round(float(px), 4)
            if sess:
                t["live_session"] = sess
                stats["tagged"] += 1
    return stats


# ---------------------------------------------------------------------------
# ⚡ Momentum burst (2026-09-24) — relative volume surging AND the print within
# the limit above today's low. Every rule, number and word lives in
# `supply_demand.momentum_burst`; this is only the plumbing that hands it the
# board's ONE live map and ONE cached-frames read. DISPLAY ONLY: the page pins
# and badges client-side; nothing here reorders, hides, pushes or enters.
# ---------------------------------------------------------------------------
def _burst_frames(symbols) -> dict:
    """ONE prices.bulk_cached_frames for the shown tiles; {} on any failure.
    Never a fetch — a cold symbol is an absent key, which reads as no_avg."""
    syms = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in syms:
            syms.append(s)
    if not syms:
        return {}
    try:
        from sepa import prices as _p
        return _p.bulk_cached_frames(syms) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("chart-maps: cached frames for the burst read failed: %s", exc)
        return {}


def _burst_hhmm(epoch) -> Optional[str]:
    try:
        return datetime.fromtimestamp(float(epoch), tz=ET).strftime("%H:%M")
    except Exception:                                           # noqa: BLE001
        return None


def _burst_tile(t: dict, snap: dict, frame, *, MB, sess, frac, half, today, xp) -> dict:
    """One tile's ⚡ read from the board's own snapshot row and cached frame."""
    ep = None
    if xp is not None:
        try:
            ep = xp(snap) if snap else None
        except Exception:                                       # noqa: BLE001
            ep = None
    prev = MB._f(snap.get("prev_day_close"))
    px = low = vol = None
    day = None
    print_session = print_source = as_of = None
    ext_print = ext_as_of = None
    if sess == "rth":
        day = today
        low = MB._f(snap.get("low"))
        vol = MB._f(snap.get("volume"))
        print_source = "snapshot"
        # A snapshot repeating yesterday (halted, not traded yet, stale) has no
        # print dated today -> no_print, never yesterday's close read as live.
        if ep is not None and ep.get("date") == today:
            px = _snapshot_print(snap)
            hm = _burst_hhmm(ep.get("epoch"))
            as_of = f"{ep['date']} {hm} ET" if hm else None
            print_session = ep.get("session")
    elif sess in ("afterhours", "closed"):
        # The CLOSED BAR. The day comes from the last trade or the frame's last
        # bar — never `_session_day(now)`, which between 00:00 and 04:00 would
        # name a day whose bar is not in the snapshot and put the measured day
        # inside its own average.
        c = MB._f(snap.get("price"))
        lo = MB._f(snap.get("low"))
        v = MB._f(snap.get("volume"))
        if c is not None and c > 0 and lo is not None and lo > 0 and v is not None and v > 0:
            px, low, vol = c, lo, v
            print_source = "snapshot"
            day = ep.get("date") if ep else MB.frame_last_day(frame)
        else:
            # Weekend / holiday: the snapshot's day fields are 0.
            day = MB.frame_last_day(frame)
            print_source = "daily_bar"
            try:
                if frame is not None and len(frame) > 0:
                    last = frame.iloc[-1]
                    px = MB._f(last.get("close"))
                    low = MB._f(last.get("low"))
                    vol = MB._f(last.get("volume"))
                    prev = MB._f(frame.iloc[-2].get("close")) if len(frame) > 1 else None
            except Exception:                                   # noqa: BLE001
                px = low = vol = prev = None
        print_session = "close"
        as_of = f"{day} close" if day else None
        if ep is not None and ep.get("session") in ("afterhours", "premarket"):
            ext_print = ep.get("price")
            hm = _burst_hhmm(ep.get("epoch"))
            ext_as_of = f"{ep.get('date')} {hm} ET" if hm else ep.get("date")
    else:
        # Pre-market (or a session the clock could not name): pass what is
        # known; the read short-circuits to unknown.
        day = today
        px = _snapshot_print(snap)
        low = MB._f(snap.get("low"))
        vol = MB._f(snap.get("volume"))
        print_source = "snapshot"
    avg = MB.avg_volume_before(frame, day) if day else None
    return MB.read(px=px, low=low, prev_close=prev, today_vol=vol, avg_vol=avg,
                   session=sess, frac=frac, half_day=half, session_day=day,
                   print_session=print_session, print_source=print_source,
                   as_of=as_of, ext_print=ext_print, ext_as_of=ext_as_of)


def attach_burst(tiles: list, out: Optional[dict] = None, *, live: Optional[dict] = None,
                 frames: Optional[dict] = None, session: Optional[str] = None,
                 now: Optional[datetime] = None) -> dict:
    """Fill `tile['burst']` (the ⚡ read) on every served tile and the board's
    `burst_rule` / `burst_note` / `burst_counts`. Returns the counts.

    `live` is the board's ONE snapshot map — None means `{}`, it is NEVER
    fetched here. `frames` None -> ONE `_burst_frames` over the tiles still to
    read. Idempotent by KEY PRESENCE. Never reorders, never drops, never
    raises: a per-tile failure leaves `tile['burst'] = None`."""
    from supply_demand import momentum_burst as MB
    tiles = tiles if isinstance(tiles, list) else []
    live = live if isinstance(live, dict) else {}
    now_et = (now or datetime.now(ET)).astimezone(ET)
    tape = session
    if not tape:
        try:
            from supply_demand import zone_edge as ZE
            tape = ZE.session_state(now_et)
        except Exception:                                       # noqa: BLE001
            tape = None
    sess, half = MB.burst_session(tape, now_et)
    frac = MB.session_frac(sess, now_et, half_day=half)
    try:
        today = _session_day(now_et).isoformat()
    except Exception:                                           # noqa: BLE001
        today = now_et.date().isoformat()

    todo = [t for t in tiles if isinstance(t, dict) and "burst" not in t]
    if todo:
        if frames is None:
            frames = _burst_frames([t.get("symbol") for t in todo])
        frames = frames if isinstance(frames, dict) else {}
        try:
            from sepa import prices as _p
            xp = getattr(_p, "extended_print", None)
        except Exception:                                       # noqa: BLE001
            xp = None
        for t in todo:
            try:
                sym = str(t.get("symbol") or "").upper()
                snap = (live.get(sym) if sym else None) or {}
                snap = snap if isinstance(snap, dict) else {}
                t["burst"] = _burst_tile(t, snap, frames.get(sym) if sym else None,
                                         MB=MB, sess=sess, frac=frac, half=half,
                                         today=today, xp=xp)
            except Exception as exc:                            # noqa: BLE001
                log.debug("chart-maps: burst read %s failed: %s", t.get("symbol"), exc)
                t["burst"] = None

    reads = [t.get("burst") for t in tiles if isinstance(t, dict)]
    cnt = MB.counts(reads)
    if out is not None:
        out["burst_rule"] = MB.rule_text()
        out["burst_note"] = MB.board_note(sess, frac, half_day=half, counts=cnt,
                                          reads=reads)
        out["burst_counts"] = cnt
    return cnt
