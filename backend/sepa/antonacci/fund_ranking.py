"""Antonacci tab: the "Trending funds" list (2026-12-25). DISPLAY ONLY: no stock, gate, card, fold or industry reads it.

Why: Ajay saw BUG, HACK, CIBR, the REIT funds and the cloud funds trending in the research and not on the tab. The tab
follows only the funds `industry_map.json` maps to a house industry label. This list shows the wider set by itself. A
broad fund and a narrow one are not the same thing (2026-12-24: BUG 12-1 +51.0%, IGV, the fund CRWD's industry reads,
-11.8%), so every row says its scope and that its holdings are not verified.

No new formula: the trend is `channel.live_state`, the 12-1 is `momentum.series_momentum`, the distance to the stop is the
build's own `_dist`, all on the same cached closed daily bars the industry rows read (one find, made by `build.heavy`).
Pure: frames in, rows out. No fetch, no write, no clock.

`fund_groups.json`: the 91 funds of the research preview by theme. `scope` (sector / broad / narrow) is OUR plain label.

Ranked: a fund IN TREND whose 12-1 is above SPY's over the same window, highest first. A theme sits where its best fund
sits, the best fund first and its others right under it. A stale or short-history fund is named, never ranked. SPY's 12-1
not known, or the last session not known = no ranking, with the reason.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from sepa.antonacci import channel as C
from sepa.antonacci import momentum as M

FUNDS_PATH = Path(__file__).with_name("fund_groups.json")
SCHEMA = 1
SCOPES = ("sector", "broad", "narrow")
TEXT = "Funds only. No stock uses this list."
SESSION_NOT_KNOWN = "the last session is not known"
SPY_NOT_KNOWN = "SPY 12-1 not known"
NOT_IN_LIST_TEXT = "{sym} is not a fund on this list: no chart."
NO_BARS_TEXT = "The price cache holds no bars for {sym}: no chart."
# `momentum`'s reason codes in plain words: the page prints what is served
REASON_WORDS = {
    M.R_NO_FRAME: "no bars on file",
    M.R_CALENDAR_SHORT: "the session calendar is too short",
    M.R_UNDER_BARS: "fewer than {need} daily bars",
    M.R_STALE: "the last session's bar is not in yet",
    M.R_MISSING_DATE: "a needed day is missing",
    M.R_BAD_CLOSE: "a bad close on file",
}


def reason_words(code: Optional[str]) -> str:
    """Plain words for a `momentum` reason code. A code not in the map is still served without underscores."""
    known = REASON_WORDS.get(code or "")
    return known.format(need=M.bars_needed()) if known else str(code or "no reason given").replace("_", " ")


def load_groups(path=None) -> Dict[str, dict]:
    """{symbol: {symbol, group, group_name, scope}} in file order. Refuses (ValueError) a malformed file, an unknown
    scope or a fund / group listed twice."""
    doc = json.loads(Path(path or FUNDS_PATH).read_text(encoding="utf-8"))
    groups = doc.get("groups") if isinstance(doc, dict) else None
    if not isinstance(groups, list) or doc.get("schema") != SCHEMA:
        raise ValueError("fund_groups.json: wrong schema")
    out: Dict[str, dict] = {}
    keys = set()
    for g in groups:
        key, name = (g.get("key"), g.get("name")) if isinstance(g, dict) else (None, None)
        if not (isinstance(key, str) and key and isinstance(name, str) and name) or key in keys:
            raise ValueError(f"fund_groups.json: bad or repeated group {key!r}")
        keys.add(key)
        if not isinstance(g.get("funds"), list):
            raise ValueError(f"fund_groups.json: {key}: funds is not a list")
        for f in g["funds"]:
            sym = f.get("symbol") if isinstance(f, dict) else None
            if not isinstance(sym, str) or not sym or sym != sym.strip().upper() or sym in out:
                raise ValueError(f"fund_groups.json: bad or repeated fund {sym!r}")
            if f.get("scope") not in SCOPES:
                raise ValueError(f"fund_groups.json: {sym}: unknown scope {f.get('scope')!r}")
            out[sym] = {"symbol": sym, "group": key, "group_name": name, "scope": f["scope"]}
    if not out:
        raise ValueError("fund_groups.json: no funds")
    return out


def _mapped(sym: str, imap: Mapping[str, Mapping]) -> dict:
    """The house industry label(s) whose map row names this fund, and that row's own holdings word."""
    labs = sorted(lab for lab, r in (imap or {}).items() if str(r.get("etf") or "").upper() == sym)
    ok = bool(labs) and all(imap[lab].get("holdings") == C.HOLDINGS_VERIFIED for lab in labs)
    return {"mapped_label": " / ".join(labs) or None, "holdings": C.HOLDINGS_VERIFIED if ok else C.HOLDINGS_UNVERIFIED}


def empty(reason: str, *, as_of: Optional[str] = None, n: Optional[int] = None) -> dict:
    return {"as_of": as_of, "rows": [], "n": n, "in_trend_n": None, "beat_spy_n": None, "stale": [],
            "not_in_cache": [], "reason": reason, "text": TEXT}


def rank(funds: Mapping[str, Mapping], frames: Mapping[str, Any], *, sessions: Sequence[date],
         session: Optional[date], spy: M.SeriesMomentum, imap: Mapping[str, Mapping]) -> dict:
    """The served `funds` block. `n` = funds on the list, `in_trend_n` = in trend now, `beat_spy_n` = of those, 12-1
    above SPY's (= the rows)."""
    from sepa.antonacci.build import _dist
    if session is None or not sessions or sessions[-1] != session:
        return empty(SESSION_NOT_KNOWN, as_of=None if session is None else session.isoformat(), n=len(funds))
    missing: List[str] = []
    stale: List[dict] = []
    trending: List[dict] = []
    for sym, f in funds.items():
        frame = frames.get(sym)
        if frame is None:
            missing.append(sym)
            continue
        st = C.live_state(sym, frame, sessions=sessions)
        if st["state"] not in (C.ACTIVE, C.INACTIVE):
            stale.append({"symbol": sym, "state": st["state"], "reason": st["reason"]})
            continue
        sm = M.series_momentum(sym, frame, sessions)
        mom = sm.mom_12_1
        if mom is None:
            stale.append({"symbol": sym, "state": "no_momentum", "reason": f"12-1 not known: {reason_words(sm.reason)}"})
            continue
        if not C.qualifies(st):
            continue
        trending.append({**f, "trend_since": st["entry_date"], "trend_since_on_or_before": st["entry_on_or_before"],
                         "mom_12_1": mom, "spy_12_1": spy.mom_12_1, "close": st["close"],
                         "stop": st["stop_next_session"], "dist_to_stop_pct": _dist(st["close"], st["stop_next_session"]),
                         **_mapped(sym, imap)})
    base = {"as_of": session.isoformat(), "rows": [], "n": len(funds), "in_trend_n": len(trending), "beat_spy_n": None,
            "stale": stale, "not_in_cache": missing, "reason": None, "text": TEXT}
    bar = spy.mom_12_1
    if bar is None or not math.isfinite(bar):
        return {**base, "reason": f"{SPY_NOT_KNOWN}: {reason_words(spy.reason or M.R_BAD_CLOSE)}"}
    by_group: Dict[str, List[dict]] = {}
    for r in sorted((x for x in trending if x["mom_12_1"] > bar), key=lambda x: (-x["mom_12_1"], x["symbol"])):
        by_group.setdefault(r["group"], []).append(r)              # first seen = its best fund, so groups are in order
    rows = [{**r, "lead": i == 0} for g in by_group.values() for i, r in enumerate(g)]
    return {**base, "rows": rows, "beat_spy_n": len(rows)}


__all__ = ["FUNDS_PATH", "SCOPES", "TEXT", "SESSION_NOT_KNOWN", "SPY_NOT_KNOWN", "NOT_IN_LIST_TEXT", "NO_BARS_TEXT",
           "REASON_WORDS", "reason_words", "load_groups", "empty", "rank"]
