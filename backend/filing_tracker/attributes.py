"""📑 Filings tab — the 🔥 Hottest columns on each served row (spec `filings` rev 2 §3.4, WP-B).

Every value comes from the engine 🔥 Hottest already reads, by name, never retyped:
- Sales / EPS / margin / quality / next ER: `rotation.hottest._decision_map` + `_earnings_map` + `_fundamentals_row`,
  trimmed to `chart_maps.high_beta_tab.FUND_ROW_KEYS` (the 🎢 High Beta precedent). Only when the research cache has
  the name; else `fund: None`.
- Sector / industry: `growth.tracker._sectors`. Theme: `sepa.universe.theme_for` (the curated 🔥 Hottest rosters).
- Heat: `rotation.heat.read` on `chart_maps.board.heat_index()` (never builds). The GROUP's Today / 5 days / 21 days
  are kept [C9]. `hot` = the HEADLINE tone only [C10]; the curated theme's own read rides beside it as `theme_heat` /
  `theme_hot` (rotation.heat's house rule: theme is reported beside the answer, never as the answer).
- Market cap: `growth.tracker._caps`; small cap = under `growth.tracker.SMALL_CAP_WARN_USD` (unknown is not small).
- Float: ONE projected find on `sepa.volume_movers._shares_coll()`; stale at `_SHARES_TTL_SEC`.
A blank is None, never 0, and a row is never dropped. Coverage counts DISTINCT names [C12].
"""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime
from typing import Optional

from zoneinfo import ZoneInfo

log = logging.getLogger("filing_tracker.attributes")

ET = ZoneInfo("America/New_York")
HEAT_TRIM = ("tone", "grain", "group", "rel_1d", "rel_5d", "rel_21d", "heat_window", "percentile", "thin", "n",
             "as_of")
THEME_TRIM = ("group", "tone", "rel_1d", "rel_5d", "rel_21d", "percentile", "thin", "n")
COVERAGE_KEYS = ("names", "fund", "cap", "float", "float_fresh", "sector", "heat", "hot", "theme", "theme_hot")
ROW_ATTR_KEYS = ("sector", "industry", "theme", "heat", "hot", "theme_heat", "theme_hot", "fund", "market_cap",
                 "small_cap", "float")


def _num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _now_epoch(now) -> float:
    if now is None:
        return time.time()
    if isinstance(now, datetime):
        return (now.replace(tzinfo=ET) if now.tzinfo is None else now).timestamp()
    try:
        return float(now)
    except (TypeError, ValueError):
        return time.time()


# ─────────────────────────────────────────────── default readers (each {} on failure)
def _sectors(symbols) -> dict:
    from growth import tracker as GT
    return GT._sectors(symbols)


def _caps(symbols) -> dict:
    from growth import tracker as GT
    return GT._caps(symbols)


def _floats(symbols) -> dict:
    """{SYM: {float_shares, as_of}} — ONE projected `$in` find on the 7-day shares cache."""
    from sepa import volume_movers as VM
    coll = VM._shares_coll()
    if coll is None:
        return {}
    return {d["_id"]: d for d in coll.find({"_id": {"$in": list(symbols)}}, {"float_shares": 1, "as_of": 1})}


def _decisions(symbols) -> dict:
    from rotation import hottest as HOT
    return HOT._decision_map(list(symbols))


def _earnings(symbols) -> dict:
    from rotation import hottest as HOT
    return HOT._earnings_map(list(symbols))


def _heat_index():
    from chart_maps import board as CB                                  # heavy: lazy, as the other tabs do
    return CB.heat_index()


def _theme_for(sym):
    from sepa import universe as U
    return U.theme_for(sym)


def _quality_info(dec):
    from rotation import hottest as HOT
    return HOT._quality_info(dec)


def _safe(fn, *a, default=None):
    try:
        out = fn(*a)
    except Exception as exc:                                            # noqa: BLE001
        log.warning("filing_tracker.attributes: %s failed: %s", getattr(fn, "__name__", "read"), type(exc).__name__)
        return default
    return out


# ─────────────────────────────────────────────── per-row trims (PURE)
def heat_block(h: Optional[dict]) -> Optional[dict]:
    """`rotation.heat.read` trimmed; the GROUP's three legs kept [C9]; `bench` a string or None, never a dict."""
    if not isinstance(h, dict):
        return None
    from rotation import heat as RH
    out = {k: h.get(k) for k in HEAT_TRIM}
    b = h.get("benchmark")
    out["bench"] = b if isinstance(b, str) else None
    out["text"] = RH.txt(h)
    return out


def theme_block(h: Optional[dict]) -> Optional[dict]:
    """The curated roster's own read beside the headline — its own numbers, no "sector" word [C10]."""
    if not isinstance(h, dict):
        return None
    side = h.get("theme_heat")
    if not isinstance(side, dict) or not side.get("group"):
        return None
    out = {k: side.get(k) for k in THEME_TRIM}
    rel = _num(side.get("rel_5d"))
    bench = h.get("benchmark") if isinstance(h.get("benchmark"), str) else None
    window = side.get("heat_window") or h.get("heat_window")
    text = str(side.get("group"))
    if rel is not None:
        text += " %+.1f%%" % rel
    if bench:
        text += " vs %s" % bench
    if window:
        text += " (%s)" % window
    if side.get("thin"):
        text += " · thin (n=%d)" % int(side.get("n") or 0)
    out["text"] = text
    return out


def float_block(doc: Optional[dict], now_ep: float) -> Optional[dict]:
    if not isinstance(doc, dict):
        return None
    shares = _num(doc.get("float_shares"))
    if shares is None or shares <= 0:
        return None
    from sepa import volume_movers as VM
    try:
        as_of = int(doc.get("as_of") or 0)
    except (TypeError, ValueError):
        as_of = 0
    if as_of <= 0:
        return {"shares": shares, "as_of": None, "stale": True}
    return {"shares": shares, "as_of": datetime.fromtimestamp(as_of, ET).strftime("%Y-%m-%d"),
            "stale": (now_ep - as_of) >= VM._SHARES_TTL_SEC}


def fund_block(sym: str, dec: dict, earn: dict) -> Optional[dict]:
    if sym not in dec:
        return None
    from chart_maps.high_beta_tab import FUND_ROW_KEYS
    from rotation import hottest as HOT
    try:
        row = HOT._fundamentals_row(sym, dec[sym], earn.get(sym))
    except Exception as exc:                                            # noqa: BLE001
        log.debug("filing_tracker.attributes: %s fundamentals row failed: %s", sym, type(exc).__name__)
        return None
    return {k: row.get(k) for k in FUND_ROW_KEYS}


# ─────────────────────────────────────────────── attach
def attach(rows: list, *, deps: Optional[dict] = None, now=None) -> dict:
    """Stamp ROW_ATTR_KEYS on every served row (in place); bulk reads ONCE for the distinct symbols.
    Returns {quality_info, heat_as_of, coverage}."""
    d = deps or {}
    now_ep = _now_epoch(now)
    syms = []
    for r in rows or []:
        s = r.get("symbol")
        if isinstance(s, str) and s and s not in syms:
            syms.append(s)

    sectors = (_safe(d.get("sectors") or _sectors, syms, default={}) or {}) if syms else {}
    caps = (_safe(d.get("caps") or _caps, syms, default={}) or {}) if syms else {}
    floats = (_safe(d.get("floats") or _floats, syms, default={}) or {}) if syms else {}
    dec = (_safe(d.get("decisions") or _decisions, syms, default={}) or {}) if syms else {}
    earn = (_safe(d.get("earnings") or _earnings, syms, default={}) or {}) if syms else {}
    idx = _safe(d.get("heat_index") or _heat_index, default=None) if syms else None
    theme_for = d.get("theme_for") or _theme_for
    from growth.tracker import SMALL_CAP_WARN_USD
    from rotation import heat as RH

    per: dict = {}
    for s in syms:
        sec, ind = None, None
        pair = sectors.get(s)
        if isinstance(pair, (tuple, list)) and len(pair) >= 2:
            sec, ind = pair[0] or None, pair[1] or None
        theme = _safe(theme_for, s, default=None)
        h = None
        if idx:
            try:
                # theme passed as looked up ("" = none): read() would otherwise look the roster up a second time
                h = RH.read(s, idx, sector=sec, industry=ind, theme=theme or "")
            except Exception as exc:                                    # noqa: BLE001
                log.debug("filing_tracker.attributes: heat read failed for %s: %s", s, type(exc).__name__)
        heat = heat_block(h)
        th = theme_block(h) if heat is not None else None
        cap = _num(caps.get(s))
        cap = cap if cap is not None and cap > 0 else None
        per[s] = {
            "sector": sec, "industry": ind, "theme": theme or None,
            "heat": heat, "hot": bool(heat and heat.get("tone") == "hot"),
            "theme_heat": th, "theme_hot": bool(th and th.get("tone") == "hot"),
            "fund": fund_block(s, dec, earn),
            "market_cap": cap, "small_cap": (cap < SMALL_CAP_WARN_USD) if cap is not None else None,
            "float": float_block(floats.get(s), now_ep),
        }

    blank = {k: None for k in ROW_ATTR_KEYS}
    blank["hot"] = blank["theme_hot"] = False
    for r in rows or []:
        r.update(per.get(r.get("symbol")) or blank)

    cov = {k: 0 for k in COVERAGE_KEYS}
    cov["names"] = len(syms)
    for a in per.values():
        cov["fund"] += a["fund"] is not None
        cov["cap"] += a["market_cap"] is not None
        cov["float"] += a["float"] is not None
        cov["float_fresh"] += bool(a["float"] and not a["float"]["stale"])
        cov["sector"] += bool(a["sector"] or a["industry"])
        cov["heat"] += a["heat"] is not None
        cov["hot"] += a["hot"]
        cov["theme"] += a["theme"] is not None
        cov["theme_hot"] += a["theme_hot"]
    cov = {k: int(v) for k, v in cov.items()}
    qi = _safe(d.get("quality_info") or _quality_info, dec, default=None) if syms else None
    return {"quality_info": qi, "heat_as_of": (idx or {}).get("as_of") if isinstance(idx, dict) else None,
            "coverage": cov}
