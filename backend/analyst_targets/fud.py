"""🔭 Analyst targets — which stored FUD report names a ticker (spec analyst-targets rev 4, §3.10; 2026-12-27).

Ajay 2026-12-27: "for our list please scan ... for ANY FUD BUT MAKE SURE they have bonde sales check mark".

Display only: no gate, rank, alert or order reads this. It filters and sorts nothing.

It looks a ticker up in the reports already stored by `chart_maps/news_fud.py`; it writes none and checks no news. Those
reports test market-wide claims, and a claim can lift a name as well as hit it, so `direction` is printed as stored. A
name in no report is not proof of no negative news, and a failed read is never shown as "not named".

FOR FUD READERS ONLY. The caller must check `_news_fud_reader(email)` (`chart_maps/api.py`) BEFORE it calls
`read_reports`, and must never put the result in a build that other users share: `attach` returns new rows for that.

Source order: the newest report that names the ticker (`news_fud.order_key`), then a count of the older ones.
Two plain finds through the handle the caller passes. No index, no write, no clock.
"""
from __future__ import annotations

import logging
from typing import Any, List, Optional

from chart_maps.news_fud import COLLECTION, order_key

log = logging.getLogger("analyst_targets.fud")

CLAIMS_SHOWN = 3
HEAD_PROJ = {"run_id": 1, "date": 1, "written_at_epoch": 1}
NAMED_PROJ = dict(HEAD_PROJ, **{"claims.id": 1, "claims.order": 1, "claims.title": 1, "claims.label": 1, "claims.exposed": 1})

HEAD_TEXT = ("FUD reports check market-wide claims. A name is listed when a claim could move it, up or down. This is not a "
             "news check of that company.")
EMPTY_TEXT = "No FUD report is stored."
UNREAD_TEXT = "stored FUD reports could not be read"
NOT_NAMED_TEXT = "no stored FUD report names it — not proof of no negative news"


def _str(v: Any) -> Optional[str]:
    return v if isinstance(v, str) and v.strip() else None


def _reports(rows) -> list:
    """The readable reports, newest first."""
    return sorted((r for r in rows if isinstance(r, dict) and isinstance(r.get("run_id"), str)), key=order_key, reverse=True)


def read_reports(db, symbols) -> dict:
    """{"state": "ok|unread", "reports": [...], "named": [...]}, both newest first. Two finds; never raises, so the tab
    still loads when this store is down."""
    syms = sorted({s for s in symbols if isinstance(s, str) and s})
    try:
        coll = db[COLLECTION]
        reports = _reports(coll.find({}, dict(HEAD_PROJ)))
        named = _reports(coll.find({"claims.exposed.symbol": {"$in": syms}}, dict(NAMED_PROJ)))
    except Exception as exc:                           # noqa: BLE001
        log.warning("analyst targets: fud reports read failed: %s", type(exc).__name__)
        return {"state": "unread", "reports": [], "named": []}
    return {"state": "ok", "reports": reports, "named": named}


def _readable(read) -> bool:
    return isinstance(read, dict) and read.get("state") == "ok"


def head(read) -> dict:
    """The payload's `fud`."""
    if not _readable(read):
        return {"state": "unread", "reports": None, "newest_run_id": None, "newest_date": None, "text": UNREAD_TEXT}
    reports = read["reports"]
    if not reports:
        return {"state": "empty", "reports": 0, "newest_run_id": None, "newest_date": None,
                "text": f"{EMPTY_TEXT} {HEAD_TEXT}"}
    return {"state": "ok", "reports": len(reports), "newest_run_id": reports[0]["run_id"],
            "newest_date": _str(reports[0].get("date")), "text": HEAD_TEXT}


def _claims_naming(report: dict, symbol: str) -> List[dict]:
    """The report's claims, in stored order, whose `exposed[].symbol` is exactly this ticker."""
    out = []
    claims = report.get("claims")
    for c in claims if isinstance(claims, list) else []:
        exposed = c.get("exposed") if isinstance(c, dict) else None
        for e in exposed if isinstance(exposed, list) else []:
            if isinstance(e, dict) and e.get("symbol") == symbol:
                out.append({"title": _str(c.get("title")), "label": _str(c.get("label")),
                            "direction": _str(e.get("direction")), "mechanism": _str(e.get("mechanism"))})
                break
    return out


def _block(state: str, text: str, **kw) -> dict:
    return {"state": state, "run_id": kw.get("run_id"), "date": kw.get("date"), "claims": kw.get("claims", []),
            "claims_more": kw.get("claims_more", 0), "older_reports": kw.get("older_reports", 0), "text": text}


def fud_block(symbol, read) -> dict:
    """One row's `fud`."""
    if not _readable(read):
        return _block("unread", UNREAD_TEXT)
    hits = [(r, cl) for r, cl in ((r, _claims_naming(r, symbol)) for r in read["named"]) if cl]
    if not hits:
        return _block("not_named", NOT_NAMED_TEXT)
    report, claims = hits[0]
    day, first, older = _str(report.get("date")), claims[0], len(hits) - 1
    text = f"named in FUD report {day or report['run_id']}: \"{first['title'] or 'untitled claim'}\""
    if first["direction"]:
        text += f" ({first['direction']})"
    more = len(claims) - 1                             # the text prints one title, so "more" counts all the others
    if more:
        text += f" · +{more} more claim{'' if more == 1 else 's'}"
    if older:
        text += f" · also in {older} older report{'' if older == 1 else 's'}"
    return _block("named", text, run_id=report["run_id"], date=day, claims=claims[:CLAIMS_SHOWN],
                  claims_more=max(0, len(claims) - CLAIMS_SHOWN), older_reports=older)


def attach(rows, read) -> list:
    """NEW row dicts with `fud` added. The rows passed in are shared between users and are never touched."""
    return [dict(r, fud=fud_block(r.get("symbol"), read)) for r in rows]
