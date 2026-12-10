"""🅿️ Premarket volume vs float (spec tapetags §3.3, package be-pm). INFO ONLY — never a filter, sort, gate, push,
alert, lane or Auto-Pilot input.

No fetch: the premarket volume is one the app already stored — the 🚩 cron pass's `premarket.pm_levels[SYM]`
(`context.pm_levels_for`, the 1-minute premarket sum) first, else the 👀 Watch tile's stored 1-minute bars flagged
`s == "pre"`. The float is the one the card already shows, through the card's own policy (`tab._float_shares_of`: a
suspect float under `GC.FLOAT_SUSPECT_POLICY == "ineligible"` is unknown); the label follows `context.rotation`'s rule
("float" vs "shares out"). No tone change at any cut.

The ⓘ lines (`measured_lines`) format EVERY number from the quick read's JSON (`C.MEASURED_PM`, written by
backend/scripts/pm_rotation_quick_2026_12_10.py); this file types none of them. A missing file → no lines, and the
chip still prints its number.
"""
from __future__ import annotations

import functools
import json
import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import tab as TAB
from chart_maps.gg_tags import constants as C
from daytrading import data as DD

log = logging.getLogger("chart_maps.gg_tags.pm")

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[2]
MEASURED_PATH = BACKEND / C.MEASURED_PM
TILE_FRAME = "1m"
TILE_PRE = "pre"

# pm_text bands: the edges where the printed figure would round to the next format (never "0%", never "100%").
X_FROM_PCT = 99.5          # "{pct:.0f}%" would print 100 → print the multiple instead
WHOLE_FROM_PCT = 9.95      # "{pct:.1f}%" would print 10.0 → print the whole number
TENTH_FROM_PCT = 0.05      # "{pct:.1f}%" would print 0.0 → print "<0.1%"

LINE_RATE = ("Of alerted names, premarket volume BEFORE the alert ≥ {cut}% of float: {hi}% of name-days reached "
             "+{win}% from the trigger vs {lo}% under ({diff:+} pts, CI {ci_lo:+} to {ci_hi:+}, placebo p {placebo_p}; "
             "{n_hi} vs {n_lo} name-days, {frm} → {to}).")
LINE_TRADE = "Same names on GG's +1R trade: {won}% won, {r:+.2f}R — no edge."
LINE_RANGE = ("Read: a bigger range both ways — ≥ {cut}% winners dipped {dip_hi}% (median) under the trigger before the "
              "peak vs {dip_lo}% under {cut}%.")
LINE_STOP = ("Of the +{win}% winners {stop_first}% hit GG's stop before the peak; ≥ {cut}%: {sf_hi}% vs {sf_lo}% "
             "({sf_diff:+} pts, CI {sf_ci_lo:+} to {sf_ci_hi:+}, placebo p {sf_placebo_p}).")
LINE_POPULATION = ("Quick read on alerted names, today's float, premarket counted before the alert; this chip counts the "
                   "whole premarket on every carded / Watch name. Not the frozen study.")


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _positive(v) -> Optional[float]:
    x = _num(v)
    return x if x is not None and x > 0 else None


def pm_volume(sym, session_iso, pass_doc, tile_doc) -> Optional[dict]:
    """{"volume", "src": "pass"|"tile", "as_of": stamp} or None.
      1. pass_doc["premarket"]["pm_levels"][SYM] when its et_date == session_iso → volume, as_of = pass_doc["at"]
      2. else the Watch tile doc of session_iso: Σ v over frames["1m"]["bars"] with s == "pre" and t[:10] == session_iso,
         as_of = tile_doc["loaded_at"]
      volume not finite or <= 0 → None (a pass row with no usable volume falls through to the tile)."""
    s = (sym or "").upper()
    if not s or not session_iso:
        return None
    pm = ((pass_doc or {}).get("premarket") or {}) if isinstance(pass_doc, dict) else {}
    levels = pm.get("pm_levels") if isinstance(pm, dict) else None
    lv = levels.get(s) if isinstance(levels, dict) else None
    if isinstance(lv, dict) and lv.get("et_date") == session_iso:
        vol = _positive(lv.get("volume"))
        if vol is not None:
            return {"volume": vol, "src": "pass", "as_of": pass_doc.get("at")}
    if not isinstance(tile_doc, dict):
        return None
    if tile_doc.get("session") not in (None, session_iso):
        return None
    frame = ((tile_doc.get("frames") or {}).get(TILE_FRAME) or {}) if isinstance(tile_doc.get("frames"), dict) else {}
    bars = frame.get("bars") if isinstance(frame, dict) else None
    total = 0.0
    for b in bars if isinstance(bars, list) else []:
        if not isinstance(b, dict) or b.get("s") != TILE_PRE:
            continue
        t = b.get("t")
        if not isinstance(t, str) or t[:10] != session_iso:
            continue
        v = _num(b.get("v"))
        if v is not None and v > 0:
            total += v
    vol = _positive(total)
    if vol is None:
        return None
    return {"volume": vol, "src": "tile", "as_of": tile_doc.get("loaded_at")}


def block(sym, vol: Optional[dict], float_block: Optional[dict], now_et) -> tuple:
    """(pm_block | None, why | None). `why` ∈ "no_volume" / "float_suspect" / "no_float"."""
    volume = _positive((vol or {}).get("volume")) if isinstance(vol, dict) else None
    if volume is None:
        return None, "no_volume"
    shares = TAB._float_shares_of(float_block)
    if shares is None:
        suspect = isinstance(float_block, dict) and bool(float_block.get("suspect"))
        return None, ("float_suspect" if suspect else "no_float")
    pct = 100.0 * volume / shares
    of = "float" if float_block.get("src") == "float" else "shares out"
    now = now_et.astimezone(ET) if isinstance(now_et, datetime) and now_et.tzinfo else now_et
    final = now.time() >= DD.ET_RTH_OPEN
    return {"pct": pct, "x": (pct / 100.0 if pct >= X_FROM_PCT else None), "volume": volume, "of": of,
            "float_text": float_block.get("text"), "float_as_of": float_block.get("as_of"),
            "src": vol.get("src"), "as_of": vol.get("as_of"), "final": final}, None


def pm_text(pct) -> str:
    """"🅿️ ×{pct/100:.1f}" at pct >= 99.5 · "🅿️ {pct:.0f}%" at 9.95 <= pct < 99.5 · "🅿️ {pct:.1f}%" at 0.05 <= pct <
    9.95 · "🅿️ <0.1%" below. Never "0%", never "100%". A non-finite or negative pct raises ValueError."""
    p = _num(pct)
    if p is None or p < 0:
        raise ValueError(f"pm_text: not a percentage: {pct!r}")
    g = C.GLYPH["pm"]
    if p >= X_FROM_PCT:
        return f"{g} ×{p / 100:.1f}"
    if p >= WHOLE_FROM_PCT:
        return f"{g} {p:.0f}%"
    if p >= TENTH_FROM_PCT:
        return f"{g} {p:.1f}%"
    return f"{g} <0.1%"


@functools.lru_cache(maxsize=1)
def measured() -> dict:
    """The quick read's JSON (`C.MEASURED_PM`, relative to backend/); a missing / unreadable / non-object file → {}."""
    try:
        body = json.loads(Path(MEASURED_PATH).read_text(encoding="utf-8"))
    except Exception as exc:                                    # noqa: BLE001
        log.info("gg_tags.pm: measured file unreadable (%s)", type(exc).__name__)
        return {}
    return body if isinstance(body, dict) else {}


def _g(v) -> str:
    return f"{float(v):g}"


def measured_lines() -> list:
    """The 🅿️ ⓘ lines, EVERY number .format()-ed from `measured()`; [] when the file is missing or malformed."""
    m = measured()
    if not m:
        return []
    try:
        w, t, d = m["win15"], m["trade"], m["dip"]
        cut, win = _g(m["cut_pct"]), _g(m["win_pct"])
        return [
            LINE_RATE.format(cut=cut, hi=w["hi_rate"], win=win, lo=w["lo_rate"], diff=w["diff"], ci_lo=w["ci_lo"],
                             ci_hi=w["ci_hi"], placebo_p=w["placebo_p"], n_hi=w["n_hi"], n_lo=w["n_lo"],
                             frm=m["window"]["from"], to=m["window"]["to"]),
            LINE_TRADE.format(won=t["won_pct"], r=t["mean_r"]),
            LINE_RANGE.format(cut=cut, dip_hi=d["hi"]["median_dip_pct"], dip_lo=d["lo"]["median_dip_pct"]),
            LINE_STOP.format(win=win, stop_first=d["all"]["stop_first_pct"], cut=cut, sf_hi=d["hi"]["stop_first_pct"],
                             sf_lo=d["lo"]["stop_first_pct"], sf_diff=d["diff"], sf_ci_lo=d["ci_lo"],
                             sf_ci_hi=d["ci_hi"], sf_placebo_p=d["placebo_p"]),
            LINE_POPULATION,
        ]
    except (KeyError, TypeError, ValueError) as exc:
        log.warning("gg_tags.pm: measured file malformed (%s)", type(exc).__name__)
        return []
