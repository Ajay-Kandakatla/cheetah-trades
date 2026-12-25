"""📐 SEPA Short Term — the three read-only routes (spec sepa_short_term v2.1 §7 frozen interface, WP-4).

  GET /sepa/short-term          the view: {state: ready|warming|error, …}. Built in a background thread and held in
                                memory (`build.cached_or_warm`); the switches F1–F5 (+ S5W_NEW_ONLY) are query
                                parameters and never rebuild. Never writes, pushes or trades.
  GET /sepa/short-term/rules    `rules.public()` — the one definitions module, with `rules_sha`.
  GET /sepa/short-term/deals    the reviewed deal record as of now, with the strict-card chip text. The strict 8/8
                                scan response is never changed; the chip is joined in the browser.
  GET /sepa/short-term/chart/{rule}/{symbol}
                                one row's chart, lazily (P6 2026-12-25, `charts.chart`): the bars of the rule's own frame
                                and only that rule's lines, read from the HELD list entry (never built inline) and ONE
                                `bars.load([symbol])`. Unknown rule → 404; a malformed symbol → 400. Nothing is added
                                to the list reply.

Signed-out requests are refused like the neighbouring /sepa routes: the app's auth middleware first, then
`auth.current_user_email` (401 inside an HTTP request with no identity). NaN never reaches a reply (`clean`).
"""
from __future__ import annotations

import asyncio
import math
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from auth import current_user_email
from sepa.short_term import bars as B
from sepa.short_term import build as BLD
from sepa.short_term import charts as CH
from sepa.short_term import deals as D
from sepa.short_term import rules as R

router = APIRouter()


def clean(o):
    """JSON-safe: non-finite floats → None, numpy scalars → Python, dates → ISO strings, tuples/sets → lists, frames
    dropped. Applied to every reply."""
    if o is None or isinstance(o, (str, bool)):
        return o
    if isinstance(o, int):
        return o
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items() if not _is_frame(v)}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o if not _is_frame(v)]
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, date):
        return o.isoformat()
    item = getattr(o, "item", None)
    if callable(item):
        try:
            return clean(item())
        except (TypeError, ValueError):
            return None
    return str(o)


def _is_frame(v) -> bool:
    return type(v).__name__ in ("DataFrame", "Series")


def _envelope(got: dict) -> dict:
    return {"state": got["state"], "view": "short_term", "header": BLD.HEADER, "reason": got.get("reason"),
            "ruleset_version": R.RULESET_VERSION, "rules_sha": R.sha(), "sections": None}


def short_term_reply(*, switches: Optional[dict] = None, now: Optional[datetime] = None, sync: bool = False) -> dict:
    """The body of GET /sepa/short-term (sync; the route runs it in a thread)."""
    now = now or datetime.now(timezone.utc)
    got = BLD.cached_or_warm(now=now, sync=sync)
    if got["state"] != BLD.STATE_READY or not got.get("entry"):
        return clean(_envelope(got))
    return clean(BLD.serve(got["entry"], switches=switches, now=now))


def deals_reply(*, now: Optional[datetime] = None) -> dict:
    """The body of GET /sepa/short-term/deals: last prices from the latest scan (a shared read, never mutated)."""
    last = {}
    try:
        scan = BLD._load_scan()
        for row in (scan or {}).get("all_results") or []:
            s = str((row or {}).get("symbol") or "").upper()
            if s:
                last[s] = row.get("last_close")
    except Exception:                                                    # noqa: BLE001 — terms still print
        last = {}
    return clean(D.public(now, last_by_symbol=last))


def chart_reply(rule: str, symbol: str, *, now: Optional[datetime] = None, load_fn=None) -> dict:
    """The body of GET /sepa/short-term/chart/{rule}/{symbol}: {v, state, reason, rules_sha, built_at, as_of, chart,
    missing}. `state` = the LIST's state (warming / error → no chart). `chart` None with a plain `missing` = no row, no
    bars, or bars that changed since the list was built. The store down → state error, never an empty chart."""
    now = now or datetime.now(timezone.utc)
    got = BLD.cached_or_warm(now=now, sync=False)
    base = {"v": CH.CHART_VERSION, "state": got["state"], "reason": got.get("reason"), "rules_sha": R.sha(),
            "rule": str(rule or "").upper(), "symbol": str(symbol or "").strip().upper(), "built_at": None,
            "as_of": None, "chart": None, "missing": None}
    if got["state"] != BLD.STATE_READY or not got.get("entry"):
        if got["state"] == BLD.STATE_WARMING:
            base["missing"] = CH.LIST_WARMING
        return clean(base)
    e = got["entry"]
    base.update(built_at=e.get("built_at"), as_of=e.get("as_of"))
    try:
        res = CH.chart(e, rule, symbol, load_fn=load_fn)
    except B.BarsUnavailable as exc:
        base.update(state=BLD.STATE_ERROR, reason=BLD._safe_reason(exc))
        return clean(base)
    base.update(chart=res["chart"], missing=res["missing"])
    return clean(base)


@router.get("/sepa/short-term")
async def sepa_short_term(
    F1: Optional[bool] = Query(None, description="hide pending cash deals (default on)"),
    F2: Optional[bool] = Query(None, description="fold extended rows away (default off: shown in Watch)"),
    F3: Optional[bool] = Query(None, description="hide RS under 70 where it applies (default on)"),
    F4: Optional[bool] = Query(None, description="fold rows under a falling 200-day (default off: shown in Watch)"),
    F5: Optional[bool] = Query(None, description="hide names under the $20M a day floor (default on)"),
    S5W_NEW_ONLY: Optional[bool] = Query(None, description="5-month wide: only names not already 8/8 (default on)"),
    email: str = Depends(current_user_email),
):
    """📐 SEPA Short Term — research, unmeasured, not the strict 8/8 list. Read-only."""
    sw = {"F1": F1, "F2": F2, "F3": F3, "F4": F4, "F5": F5, "S5W_NEW_ONLY": S5W_NEW_ONLY}
    body = await asyncio.to_thread(short_term_reply, switches=sw)
    return JSONResponse(body)


@router.get("/sepa/short-term/rules")
async def sepa_short_term_rules(email: str = Depends(current_user_email)):
    """The ruleset: every rule, number, label and source, with `rules_sha`."""
    return JSONResponse(clean(R.public()))


@router.get("/sepa/short-term/deals")
async def sepa_short_term_deals(email: str = Depends(current_user_email)):
    """The reviewed deal record as of now, and the strict-card chip text."""
    body = await asyncio.to_thread(deals_reply)
    return JSONResponse(body)


@router.get("/sepa/short-term/chart/{rule}/{symbol}")
async def sepa_short_term_chart(rule: str, symbol: str, email: str = Depends(current_user_email)):
    """One SEPA Short Term row's chart: the rule's own frame and lines, read-only, one name per call."""
    if not CH.known_rule(rule):
        return JSONResponse({"detail": f"unknown SEPA Short Term rule {str(rule)[:40]!r}"}, status_code=404)
    if not CH.valid_symbol(symbol):
        return JSONResponse({"detail": "not a ticker symbol"}, status_code=400)
    body = await asyncio.to_thread(chart_reply, rule, symbol)
    return JSONResponse(body)


__all__ = ["router", "clean", "short_term_reply", "deals_reply", "chart_reply"]
