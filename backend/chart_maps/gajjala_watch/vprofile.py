"""📊 Gajjala's Watch — a volume profile on every Watch chart (2026-11-29, spec vprofile §3.2, WP be).

Ajay, verbatim (2026-11-29): "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
day market open to current please? Like the one on Trading view". Then (2026-11-29): "Ignore the delta..I have to learn
that concept for now I will stick with Gajjals.. Just do the volume profile" — so each row is ONE number, its volume:
nothing sided is stored or served (an older stored block's two per-row numbers are summed on the way out).

🔴 Outside Gajjala's playbook (he asked anyway). Display only, UNMEASURED: no alert, push, gate, sort, filter, lane or
trade reads it. Only build.py (the writer) and payload.py (the board GET) import this module.

THE engine only: `orderflow.tape`'s spread-over-low..high profile function (one call, in `compute`), which shares the
house value-area walk with the 🎯 POC engine; a row's volume is the engine's two per-row parts added back together (the
very total the shared walk ranked). This wrapper holds NO profile formula — it only CHOOSES THE ROWS:
  * the window = the previous market session (`prev_market_day`, the function `bars.frames_for` uses) from its
    ET_RTH_OPEN to now, its after-hours, today's pre-market and today's session included;
  * closed minutes only — the candles' own settle rule (`GC.BAR_SETTLE_SEC`, read at CALL time);
  * prices fed in CENTS (si_poc's PRICE_UNIT, HIS CALL 2 of the POC spec) so the engine's 2-decimal print keeps the
    sub-dollar tick; words at si_poc's PX_DP under PRICE_SPLIT, 2 decimals at or over it.
The block is stored on the tile doc (`TILE_KEY`) by `build.tile_update` every loaded minute and served per row by
`payload._build` from the board's existing single tile read (no provider call on the GET).
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

log = logging.getLogger("chart_maps.gajjala_watch.vprofile")

ET = ZoneInfo("America/New_York")

# ── constants (every number by name) ──────────────────────────────────────────────────────────────────────────────
VPROFILE_ON = True                    # MINE — kill switch: False → no tile key written, no row key / info text served
TILE_KEY = "vprofile"                 # TRANSPORT — the tile doc key == the row key
METHOD = "volume_at_price_1m"         # TRANSPORT
STORED_KEYS = ("rows", "poc_i", "val_i", "vah_i", "poc", "val", "vah", "lo", "hi", "bars",
               "from_et", "to_et", "prev_session", "prev_missing", "px_dp", "method")
SERVED_KEYS = STORED_KEYS + ("as_of", "stale", "title", "row_text", "poc_text", "off_text")
ROW_LEN = 3                           # TRANSPORT — a row = [lo, hi, volume]
LEGACY_ROW_LEN = 4                    # TRANSPORT — a block stored before this change: [lo, hi, part, part] → summed
STAMP_FMT = "%Y-%m-%d %H:%M"          # TRANSPORT — the window stamps (ET)
_OHLC = ("open", "high", "low", "close")
_NUM_KEYS = ("poc", "val", "vah", "lo", "hi", "bars")
_INDEX_KEYS = ("poc_i", "val_i", "vah_i")
_STR_KEYS = ("from_et", "to_et", "prev_session")

# ── words (served) ─────────────────────────────────────────────────────────────────────────────────────────────────
TITLE_FMT = ("📊 Volume profile {from_et} → {to_et} ET, extended hours included · {bars} one-minute bars in {n} rows · "
             "{vol} shares · POC {poc} · value area {val}–{vah} ({pct}% of the volume)")
AS_OF_TEXT = "As of {as_of}"
STALE_TEXT = "⚠️ Not refreshed since {as_of} — this is the last good profile."
PREV_MISSING_TEXT = "No bars stored for the previous session ({prev}) — this profile is today only."
METHOD_TEXT = "Each minute's volume is spread evenly over the price rows its low–high touched."
UNMEASURED_TEXT = "Display only — UNMEASURED: nothing says it predicts a move; no alert, rule, sort or trade reads it."
PLAYBOOK_TEXT = "🔴 Outside Gajjala's playbook."
ROW_TEXT = "{lo}–{hi} · {vol} shares"                                    # the FE fills it (numbers only)
POC_TEXT = "POC {poc} — the busiest row · value area {val}–{vah} ({pct}% of the volume)"
OFF_TEXT = {"above": "▲ {pct}% of this profile's volume traded above this chart",
            "below": "▼ {pct}% of this profile's volume traded below this chart"}   # the FE fills {pct}
RULES_FMT = ("📊 Volume profile (the right side of every Watch chart): the volume traded at each price from the previous "
             "session's {open} ET open to now — its after-hours, today's pre-market and today's session included — in {n} "
             "rows, one bar per row sized by its volume; the dashed gold line is the POC (the busiest row), the dotted "
             "lines bound the {pct}% value area, and while 📊 is on the chart's price scale widens to fit the whole "
             "profile (tall runners draw shorter candles). It moves with the board every minute.")


# ── helpers ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _day(session) -> date:
    return session if isinstance(session, date) and not isinstance(session, datetime) else \
        date.fromisoformat(str(session)[:10])


def _num(v) -> bool:
    """A real finite number (never a bool)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _pct() -> int:
    from orderflow import tape as TP
    return int(TP.VALUE_AREA_PCT * 100)


def _utc_index(idx) -> pd.DatetimeIndex:
    """Any index → a naive UTC DatetimeIndex (a naive index IS UTC — the minute loader's)."""
    di = pd.DatetimeIndex(idx)
    if di.tz is not None:
        di = di.tz_convert("UTC").tz_localize(None)
    return di


# ── the window ─────────────────────────────────────────────────────────────────────────────────────────────────────
def window_of(raw, session, now) -> tuple:
    """(frame | None, prev: date, prev_missing: bool, start_et: datetime). prev = prev_market_day(session) (the SAME
    function bars.frames_for uses → Monday → Friday, after a holiday → the session before it). start = prev at
    ET_RTH_OPEN (ET → naive UTC; DST-correct). Keeps rows with index >= start AND index + 1 minute <= _utc_naive(now)
    − GC.BAR_SETTLE_SEC (closed minutes only — the candles' own settle rule: bars.closed_only applies `index <= cutoff`
    to the RIGHT-labelled resampled bars; the raw index is the bar START, hence + 1 minute). GC.BAR_SETTLE_SEC is read
    at CALL time. prev_missing = no kept row falls on `prev` (ET date)."""
    from catalysts.medical.reaction import prev_market_day
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala import constants as GC
    from daytrading.data import ET_RTH_OPEN
    prev = prev_market_day(_day(session))
    start_et = datetime.combine(prev, ET_RTH_OPEN, tzinfo=ET)
    if raw is None or not len(raw):
        return None, prev, True, start_et
    start = pd.Timestamp(start_et).tz_convert("UTC").tz_localize(None)
    cutoff = B._utc_naive(now) - pd.Timedelta(seconds=GC.BAR_SETTLE_SEC)
    idx = _utc_index(raw.index)
    keep = (idx >= start) & (idx + pd.Timedelta(minutes=1) <= cutoff)
    frame = raw[keep]
    if not len(frame):
        return None, prev, True, start_et
    frame = frame.copy()
    frame.index = idx[keep]
    frame = frame.sort_index(kind="stable")
    et = frame.index.tz_localize("UTC").tz_convert(ET)
    prev_missing = not bool((et.date == prev).any())
    return frame, prev, prev_missing, start_et


# ── the stored block ───────────────────────────────────────────────────────────────────────────────────────────────
def compute(raw, session, now) -> Optional[dict]:
    """The STORED block (STORED_KEYS, in that order) or None. The window frame with open / high / low / close ×
    SP.PRICE_UNIT (volume as is) → THE engine (one call) → prices ÷ SP.PRICE_UNIT rounded to SP.PX_DP; a row's volume
    (the engine's two per-row parts added) rounded to whole shares. from_et = start_et when the previous session is present, else the first
    kept bar's start; to_et = the last kept bar's start + 1 minute (both ET, STAMP_FMT). px_dp = SP.PX_DP when
    lo < SP.PRICE_SPLIT else 2. Any non-finite number anywhere → None (never a NaN stored)."""
    from chart_maps.gajjala import si_poc as SP
    from orderflow import tape as TP
    frame, prev, prev_missing, start_et = window_of(raw, session, now)
    if frame is None or any(c not in frame.columns for c in _OHLC + ("volume",)):
        return None
    feed = pd.DataFrame({c: pd.to_numeric(frame[c], errors="coerce") for c in _OHLC + ("volume",)}, index=frame.index)
    for c in _OHLC:
        feed[c] = feed[c] * SP.PRICE_UNIT
    ans = TP.volume_profile_delta(feed)
    if not isinstance(ans, dict):
        return None
    unit, dp = SP.PRICE_UNIT, SP.PX_DP
    px = lambda v: round(float(v) / unit, dp)  # noqa: E731
    sh = lambda v: int(round(float(v)))  # noqa: E731
    try:
        rows = [[px(r[0]), px(r[1]), sh(float(r[2]) + float(r[3]))] for r in ans["rows"]]
        lo, hi = px(ans["session_low"]), px(ans["session_high"])
        first = frame.index[0].tz_localize("UTC").tz_convert(ET)
        last = frame.index[-1].tz_localize("UTC").tz_convert(ET) + timedelta(minutes=1)
        block = {"rows": rows, "poc_i": int(ans["poc_index"]), "val_i": int(ans["val_index"]),
                 "vah_i": int(ans["vah_index"]), "poc": px(ans["poc"]), "val": px(ans["value_area_low"]),
                 "vah": px(ans["value_area_high"]), "lo": lo, "hi": hi, "bars": int(ans["bars"]),
                 "from_et": (start_et if not prev_missing else first).strftime(STAMP_FMT),
                 "to_et": last.strftime(STAMP_FMT), "prev_session": prev.isoformat(),
                 "prev_missing": bool(prev_missing), "px_dp": dp if lo < SP.PRICE_SPLIT else 2, "method": METHOD}
    except (TypeError, ValueError, KeyError, IndexError, OverflowError):
        return None
    nums = [v for r in rows for v in r] + [block[k] for k in _NUM_KEYS]
    if not all(_num(v) for v in nums):
        return None
    return {k: block[k] for k in STORED_KEYS}


def tile_block(fr, session, now) -> Optional[dict]:
    """compute(getattr(fr, "raw", None), session, now), fenced: any exception → None + ONE log.debug line."""
    try:
        return compute(getattr(fr, "raw", None), session, now)
    except Exception as exc:                                    # noqa: BLE001 — display only; never breaks a tile write
        log.debug("gajjala watch: volume profile failed: %s", type(exc).__name__)
        return None


# ── the served row key ─────────────────────────────────────────────────────────────────────────────────────────────
def _rows_out(rows) -> list:
    """[lo, hi, volume] per row; a legacy row (LEGACY_ROW_LEN numbers, stored before this change) → its two parts summed."""
    return [[r[0], r[1], r[2] + (r[3] if len(r) == LEGACY_ROW_LEN else 0)] for r in rows]


def _valid(b) -> bool:
    """The junk list of `served` (False = junk)."""
    from chart_maps.gajjala import si_poc as SP
    from orderflow import tape as TP
    if not isinstance(b, dict) or any(k not in b for k in STORED_KEYS):
        return False
    rows = b["rows"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= TP.PROFILE_BUCKETS:
        return False
    prev = None
    for r in rows:
        if not isinstance(r, list) or len(r) not in (ROW_LEN, LEGACY_ROW_LEN) or not all(_num(v) for v in r):
            return False
        if r[0] > r[1] or any(v < 0 for v in r[2:]):
            return False
        if prev is not None and (r[0] < prev[0] or r[1] < prev[1]):
            return False                                       # DECREASING — equal neighbouring edges are allowed (C7)
        prev = r
    if not all(_num(b[k]) for k in _NUM_KEYS):
        return False
    for k in _INDEX_KEYS:
        v = b[k]
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < len(rows):
            return False
    if not all(isinstance(b[k], str) for k in _STR_KEYS) or not isinstance(b["prev_missing"], bool):
        return False
    px_dp = b["px_dp"]
    if isinstance(px_dp, bool) or px_dp not in (2, SP.PX_DP):
        return False
    return True


def served(doc, *, as_of: Optional[str], stale: bool) -> Optional[dict]:
    """The row's `vprofile` (SERVED_KEYS) from a tile doc's stored block, or None (no doc / no block / junk). Rows go out
    as [lo, hi, volume] (`_rows_out` — a legacy block's extra keys are dropped, its two per-row parts summed), method =
    METHOD; as_of /
    stale as given; title = TITLE_FMT line (vol = the rows' total), then PREV_MISSING_TEXT when prev_missing, then
    (STALE_TEXT if stale else AS_OF_TEXT) when as_of, then METHOD_TEXT, then UNMEASURED_TEXT — joined by "\\n";
    row_text = ROW_TEXT; poc_text = POC_TEXT formatted; off_text = dict(OFF_TEXT). Prices in the words use
    f"{p:.{px_dp}f}", shares f"{n:,}"."""
    b = doc.get(TILE_KEY) if isinstance(doc, dict) else None
    if not _valid(b):
        return None
    out = {k: (_rows_out(b[k]) if k == "rows" else b[k]) for k in STORED_KEYS}
    out["method"] = METHOD                                     # what the served rows ARE (a legacy block's too)
    dp = int(b["px_dp"])
    p = lambda v: f"{v:.{dp}f}"  # noqa: E731
    vol = sum(r[2] for r in out["rows"])
    pct = _pct()
    lines = [TITLE_FMT.format(from_et=b["from_et"], to_et=b["to_et"], bars=f"{int(b['bars']):,}", n=len(b["rows"]),
                              vol=f"{int(round(vol)):,}", poc=p(b["poc"]), val=p(b["val"]), vah=p(b["vah"]), pct=pct)]
    if b["prev_missing"]:
        lines.append(PREV_MISSING_TEXT.format(prev=b["prev_session"]))
    if as_of:
        lines.append((STALE_TEXT if stale else AS_OF_TEXT).format(as_of=as_of))
    lines += [METHOD_TEXT, UNMEASURED_TEXT]
    out.update({"as_of": as_of, "stale": bool(stale), "title": "\n".join(lines), "row_text": ROW_TEXT,
                "poc_text": POC_TEXT.format(poc=p(b["poc"]), val=p(b["val"]), vah=p(b["vah"]), pct=pct),
                "off_text": dict(OFF_TEXT)})
    return {k: out[k] for k in SERVED_KEYS}


def rules_line() -> str:
    """The ⓘ sentence — RULES_FMT with the open, the row count and the value-area share read at CALL time, then the
    method, the UNMEASURED and the playbook words."""
    from daytrading import data as DD
    from orderflow import tape as TP
    return (RULES_FMT.format(open=DD.ET_RTH_OPEN.strftime("%H:%M"), n=TP.PROFILE_BUCKETS, pct=_pct())
            + " " + METHOD_TEXT + " " + UNMEASURED_TEXT + " " + PLAYBOOK_TEXT)
