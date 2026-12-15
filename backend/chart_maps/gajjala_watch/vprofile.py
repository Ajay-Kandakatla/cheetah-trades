"""📊 Gajjala's Watch — a volume profile with buy / sell delta on every Watch chart (2026-11-29, spec vprofile §3.2, WP be).

Ajay, verbatim (2026-11-29): "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
day market open to current please? Like the one on Trading view".

🔴 Outside Gajjala's playbook (he asked anyway). Display only, UNMEASURED: no alert, push, gate, sort, filter, lane or
trade reads it. Only build.py (the writer) and payload.py (the board GET) import this module — and vp_refresh.py
(the on-demand writer, 2026-12-01, spec vpbtn), and gajjala/card_frames.py (the card GET, a READER of `served` only:
2026-12-15, spec aplusvp — the 🅰️ Past A+ charts).

THE engine only: `orderflow.tape`'s profile-with-delta function (one call, in `compute`), which shares the house
value-area walk with the 🎯 POC engine. This wrapper holds NO profile formula — it only CHOOSES THE ROWS:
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
AT_KEY = "vprofile_at"                # TRANSPORT — the tile doc's stamp of an on-demand 📊 write (vp_refresh.py)
TO_KEY = "vprofile_to"                # TRANSPORT — the to_et of the block that on-demand write stored; a later loop write
                                      # changes the block, not this
METHOD = "bar_direction_1m"           # TRANSPORT
STORED_KEYS = ("rows", "poc_i", "val_i", "vah_i", "poc", "val", "vah", "lo", "hi", "buy", "sell", "bars",
               "from_et", "to_et", "prev_session", "prev_missing", "px_dp", "method")
SERVED_KEYS = STORED_KEYS + ("delta", "as_of", "stale", "title", "row_text", "poc_text", "off_text")
STAMP_FMT = "%Y-%m-%d %H:%M"          # TRANSPORT — the window stamps (ET)
_OHLC = ("open", "high", "low", "close")
_NUM_KEYS = ("poc", "val", "vah", "lo", "hi", "buy", "sell", "bars")
_INDEX_KEYS = ("poc_i", "val_i", "vah_i")
_STR_KEYS = ("from_et", "to_et", "prev_session")

# ── words (served) ─────────────────────────────────────────────────────────────────────────────────────────────────
TITLE_FMT = ("📊 Volume profile {from_et} → {to_et} ET, extended hours included · {bars} one-minute bars in {n} rows · "
             "POC {poc} · value area {val}–{vah} ({pct}% of the volume) · buy {buy} · sell {sell} · delta {delta}")
AS_OF_TEXT = "As of {as_of}"
STALE_TEXT = "⚠️ Not refreshed since {as_of} — this is the last good profile."
PREV_MISSING_TEXT = "No bars stored for the previous session ({prev}) — this profile is today only."
METHOD_TEXT = ("Buy / sell is an APPROXIMATION from 1-minute bars: a minute's volume counts as buying when it closed above "
               "its open and as selling when it closed below; a flat minute follows the change from the previous close, "
               "else half each. Not true order-flow delta. Each minute's volume is spread evenly over the price rows its "
               "low–high touched.")
UNMEASURED_TEXT = "Display only — UNMEASURED: nothing says it predicts a move; no alert, rule, sort or trade reads it."
PLAYBOOK_TEXT = "🔴 Outside Gajjala's playbook."
ROW_TEXT = "{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}"          # the FE fills it (numbers only)
POC_TEXT = "POC {poc} — the busiest row · value area {val}–{vah} ({pct}% of the volume)"
OFF_TEXT = {"above": "▲ {pct}% of this profile's volume traded above this chart",
            "below": "▼ {pct}% of this profile's volume traded below this chart"}   # the FE fills {pct}
RULES_FMT = ("📊 Volume profile (the right side of every Watch chart): the volume traded at each price from the previous "
             "session's {open} ET open to now — its after-hours, today's pre-market and today's session included — in {n} "
             "rows; the dashed gold line is the POC (the busiest row), the dotted lines bound the {pct}% value area, the "
             "brighter half of a row is the side that won it, and while 📊 is on the chart's price scale widens to fit the "
             "whole profile (tall runners draw shorter candles). It moves with the board every minute.")
REFRESH_TEXT = ("Tap 📊 Volume profile at the bottom of a Watch card to recompute that one name's profile now — also "
                "when the board is not refreshing.")     # MINE — HIS CALL 8 (spec vpbtn, 2026-12-01)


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
    SP.PRICE_UNIT (volume as is) → THE engine (one call) → prices ÷ SP.PRICE_UNIT rounded to SP.PX_DP; buy / sell per
    row and the totals rounded to whole shares. from_et = start_et when the previous session is present, else the first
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
        rows = [[px(r[0]), px(r[1]), sh(r[2]), sh(r[3])] for r in ans["rows"]]
        lo, hi = px(ans["session_low"]), px(ans["session_high"])
        first = frame.index[0].tz_localize("UTC").tz_convert(ET)
        last = frame.index[-1].tz_localize("UTC").tz_convert(ET) + timedelta(minutes=1)
        block = {"rows": rows, "poc_i": int(ans["poc_index"]), "val_i": int(ans["val_index"]),
                 "vah_i": int(ans["vah_index"]), "poc": px(ans["poc"]), "val": px(ans["value_area_low"]),
                 "vah": px(ans["value_area_high"]), "lo": lo, "hi": hi, "buy": sh(ans["buy"]), "sell": sh(ans["sell"]),
                 "bars": int(ans["bars"]),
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
        if not isinstance(r, list) or len(r) != 4 or not all(_num(v) for v in r):
            return False
        if r[0] > r[1] or r[2] < 0 or r[3] < 0:
            return False
        if prev is not None and (r[0] < prev[0] or r[1] < prev[1]):
            return False                                       # DECREASING — equal neighbouring edges are allowed (C7)
        prev = r
    if not all(_num(b[k]) for k in _NUM_KEYS) or b["buy"] < 0 or b["sell"] < 0:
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
    """The row's `vprofile` (SERVED_KEYS) from a tile doc's stored block, or None (no doc / no block / junk). Adds
    delta = buy − sell; as_of / stale as given; title = TITLE_FMT line, then PREV_MISSING_TEXT when prev_missing, then
    (STALE_TEXT if stale else AS_OF_TEXT) when as_of, then METHOD_TEXT, then UNMEASURED_TEXT — joined by "\\n";
    row_text = ROW_TEXT; poc_text = POC_TEXT formatted; off_text = dict(OFF_TEXT). Prices in the words use
    f"{p:.{px_dp}f}", shares f"{n:,}", delta TP._signed_shares."""
    from orderflow import tape as TP
    b = doc.get(TILE_KEY) if isinstance(doc, dict) else None
    if not _valid(b):
        return None
    out = {k: ([list(r) for r in b[k]] if k == "rows" else b[k]) for k in STORED_KEYS}
    dp = int(b["px_dp"])
    p = lambda v: f"{v:.{dp}f}"  # noqa: E731
    delta = b["buy"] - b["sell"]
    pct = _pct()
    lines = [TITLE_FMT.format(from_et=b["from_et"], to_et=b["to_et"], bars=f"{int(b['bars']):,}", n=len(b["rows"]),
                              poc=p(b["poc"]), val=p(b["val"]), vah=p(b["vah"]), pct=pct, buy=f"{int(b['buy']):,}",
                              sell=f"{int(b['sell']):,}", delta=TP._signed_shares(delta))]
    if b["prev_missing"]:
        lines.append(PREV_MISSING_TEXT.format(prev=b["prev_session"]))
    if as_of:
        lines.append((STALE_TEXT if stale else AS_OF_TEXT).format(as_of=as_of))
    lines += [METHOD_TEXT, UNMEASURED_TEXT]
    out.update({"delta": delta, "as_of": as_of, "stale": bool(stale), "title": "\n".join(lines), "row_text": ROW_TEXT,
                "poc_text": POC_TEXT.format(poc=p(b["poc"]), val=p(b["val"]), vah=p(b["vah"]), pct=pct),
                "off_text": dict(OFF_TEXT)})
    return {k: out[k] for k in SERVED_KEYS}


def rules_line() -> str:
    """The ⓘ sentence — RULES_FMT with the open, the row count and the value-area share read at CALL time, then the
    on-demand 📊 button's sentence (REFRESH_TEXT, 2026-12-01), the method, the UNMEASURED and the playbook words."""
    from daytrading import data as DD
    from orderflow import tape as TP
    return (RULES_FMT.format(open=DD.ET_RTH_OPEN.strftime("%H:%M"), n=TP.PROFILE_BUCKETS, pct=_pct())
            + " " + REFRESH_TEXT + " " + METHOD_TEXT + " " + UNMEASURED_TEXT + " " + PLAYBOOK_TEXT)
