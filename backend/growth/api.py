"""🚀 Explosive Growth API — read-only.

Nothing here runs the screen inline: GET /growth/board reads the stored doc
that the weekly cron built. POST /growth/refresh rebuilds it on demand (his
"make sure we are going to update this list as new one come to the market").
"""
from __future__ import annotations

import asyncio
import logging
import math

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from . import alerts as A
from . import arrivals as _arr
from . import screen_measured as _sm
from . import tracker as T

log = logging.getLogger("growth.api")

router = APIRouter(tags=["growth"])


def _scrub(o):
    """NaN / inf -> None, recursively. A NaN survives json.dumps in Python and
    breaks the frontend's JSON.parse — the same bug that once stuck the SEPA
    scan button on 'Scanning…'."""
    if isinstance(o, dict):
        return {k: _scrub(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_scrub(v) for v in o]
    if isinstance(o, float):
        return None if (o != o or math.isinf(o)) else o
    return o


def _median(v):
    v = sorted(x for x in v if isinstance(x, (int, float)) and x == x)
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else round((v[n // 2 - 1] + v[n // 2]) / 2.0, 2)


TOP_N_SYMBOLS = 10
"""How many tickers a sector / industry row lists.

Ajay 2026-09-12: "I need them to be clickable in to tickers and pick the top
10 in each sector." Ranked by sales growth, richest first — the same axis the
group's median is computed on, so the list and the number agree. `n` stays the
TRUE count so the row can say "+N more" instead of quietly truncating.
"""


def _top(rows: list) -> list:
    """The TOP_N_SYMBOLS richest-growth symbols in `rows`, richest first."""
    ranked = sorted(rows, key=lambda x: -(x.get("sales_growth_pct") or 0))
    return [x["symbol"] for x in ranked[:TOP_N_SYMBOLS]]


def _sector_totals() -> dict:
    """{sector: how many SCANNED names sit in it} — the denominator.

    Ajay 2026-09-11: "I wanna see the secorts in the growth.. To show that only
    some are growing." A count of 11 means nothing on its own; 11 OF 306 is the
    statement he asked for. Same GICS axis the 🔥 Hottest tab groups by."""
    try:
        from portfolio.store import _get_db
        db = _get_db()
        if db is None:
            return {}
        scanned = {(d.get("symbol") or "").upper()
                   for d in db.sepa_research_cache.find({}, {"symbol": 1})
                   if d.get("symbol")}
        # Direct Mongo read — heals for itself, same as growth.tracker.
        from companies.sector_overrides import apply as _fix_sector
        out = {}
        for d in db.companies.find({"symbol": {"$in": list(scanned)}},
                                   {"symbol": 1, "sector": 1}):
            sec = (_fix_sector(d) or d).get("sector")
            if sec:
                out[sec] = out.get(sec, 0) + 1
        return out
    except Exception as exc:                                   # noqa: BLE001
        log.warning("growth.api: sector totals failed: %s", exc)
        return {}


def _group(rows: list) -> list:
    """Sector -> industries -> names, richest sales growth first at every level.

    The same shape as the 🔥 Hottest tab so the two boards read alike. A row
    with no sector lands in an explicit "(unmapped)" bucket rather than being
    dropped — a missing GICS tag must never silently shrink the board."""
    totals = _sector_totals()
    by_sec = {}
    for r in rows:
        by_sec.setdefault(r.get("sector") or "(unmapped)", []).append(r)

    out = []
    for sec, names in by_sec.items():
        by_ind = {}
        for r in names:
            by_ind.setdefault(r.get("industry") or "(unmapped)", []).append(r)
        inds = [{
            "group": ind,
            "n": len(rs),
            "median_sales_growth_pct": _median([x.get("sales_growth_pct") for x in rs]),
            "median_eps_growth_pct": _median([x.get("q_eps_growth_pct") for x in rs]),
            "symbols": _top(rs),
        } for ind, rs in by_ind.items()]
        inds.sort(key=lambda g: -(g["median_sales_growth_pct"] or 0))
        scanned = totals.get(sec)
        out.append({
            "group": sec,
            "n": len(names),
            "n_scanned": scanned,
            # "11 of 306" — the whole point of the grouping
            "hit_rate_pct": (round(100.0 * len(names) / scanned, 2)
                             if scanned else None),
            "median_sales_growth_pct": _median([x.get("sales_growth_pct") for x in names]),
            "median_eps_growth_pct": _median([x.get("q_eps_growth_pct") for x in names]),
            "industries": inds,
            "symbols": _top(names),
        })
    out.sort(key=lambda g: (-g["n"], -(g["median_sales_growth_pct"] or 0)))
    return out


def _payload(doc: dict) -> dict:
    rows = doc.get("rows") or []
    # Dilution / cash-vs-debt / EV-Sales / FCF-yield (Ajay 2026-09-13), attached
    # at READ time and deliberately not baked into the stored doc.
    #
    # This board is rebuilt ONCE A WEEK (Sundays), while these metrics refresh
    # every 36h. Persisting them inside `build()` would freeze a balance sheet
    # to whatever it was the Sunday the screen last ran, and a name that raised
    # stock on Tuesday would still read as undiluted on Saturday. Reading them
    # here costs one projected Mongo query over ~29 symbols.
    try:
        from sepa import board_metrics as _bm
        _bm.attach(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: board_metrics attach failed: %s", exc)
    # "just reported" (Ajay 2026-09-17), attached at READ time for the same
    # reason: the board rebuilds weekly, so a report date baked into build()
    # would be up to seven days stale. A CALENDAR FACT — it orders nothing,
    # filters nothing and gates nothing, and it is not measured.
    ef = {}
    try:
        from growth import earnings_fresh as _ef
        ef = _ef.attach(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: earnings_fresh attach failed: %s", exc)
    # 📅 "since the report" (Ajay 2026-09-21, item #3) — a FACT between two
    # dates, attached at READ time like the two blocks above and for the same
    # reason. ONE calendar read + ONE price-cache read for the whole board; it
    # orders nothing, filters nothing and gates nothing. Its own try/except:
    # a cold price cache must leave the column blank, never take the tab down.
    srs = None
    try:
        from sepa import since_report as _sr
        srs = _sr.attach_growth(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: since_report attach failed: %s", exc)
    # 💎 Capital quality (Ajay 2026-09-22, "very less capital and hi ROI"),
    # attached at READ time for the same reason as the three blocks above: it
    # reads the balance-sheet fields `board_metrics.attach` just flattened, and
    # those refresh every 36h against a board rebuilt weekly.
    #
    # It MUST run after `_bm.attach` — every component reads a field that call
    # puts on the row. Its own try/except: a cold peer cohort or a provider
    # shape change must leave the read off the rows, never take the tab down.
    #
    # Rule #10: it changes nothing about what this board selects. It sorts
    # nothing, filters nothing and gates nothing; it is NOT measured, and it
    # carries `measured_note` saying so on its own face.
    cq = None
    try:
        from growth import capital_quality as _cq
        cq = _cq.attach(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: capital_quality attach failed: %s", exc)
    # ✨ Arrivals (Ajay 2026-10-12, "I saw an alert for 7 in explosive growth"),
    # attached at READ time from the ONE ledger the push reads. Only the ledger
    # read sits under try/except: a Mongo hiccup leaves the rows unmarked and
    # `arrivals == []`, never takes the tab down. `summary()` touches no db.
    # It sorts nothing, filters nothing and gates nothing (Rule #10).
    arr = []
    try:
        arr = _arr.attach(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: arrivals attach failed: %s", exc)
    # 🔗 Which other Chart Maps tabs each arrival is ALSO on (his-call #8,
    # 2026-10-12), from ONE read of the per-tab membership snapshot. Its own
    # try/except: a missing module, a cold collection or a Mongo hiccup leaves
    # `also_on` off the arrivals and never takes the tab down (Rule #10: it
    # sorts, filters and gates nothing).
    try:
        from chart_maps import membership as _mem
        _mem.attach_also_on(arr)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: membership attach failed: %s", exc)
    # The screen caps at MAX_ROWS BEFORE the browser sees anything, and it caps
    # by SALES GROWTH. That matters now the board sorts client-side (2026-09-12,
    # Ajay: "sort this by demand intact"): at the cap, a demand sort ranks
    # within the sales-growth top N and an intact name at N+1 is not merely
    # ranked low, it is absent. 29 of 300 today, so it has never bound — but a
    # cap the reader cannot see is exactly how a truncated list reads as a
    # complete one. Said in the payload so the board can say it out loud.
    return _scrub({
        "rows": rows,
        "n": len(rows),
        "max_rows": T.MAX_ROWS,
        "capped": len(rows) >= T.MAX_ROWS,
        "groups": _group(rows),
        "earnings_fresh_summary": ef or None,
        "since_report_summary": srs,
        "capital_quality_summary": cq,
        **_arr.summary(arr),
        "built_at": (doc.get("built_at").isoformat()
                     if hasattr(doc.get("built_at"), "isoformat")
                     else doc.get("built_at")),
        "screen": doc.get("screen") or {
            "min_sales_growth_pct": T.MIN_SALES_GROWTH_PCT,
            "min_eps_growth_pct": T.MIN_EPS_GROWTH_PCT,
            "min_prior_sales_pct": T.MIN_PRIOR_SALES_PCT,
            "cap_floor": T.MIN_CAP_USD,
            "universe_mode": T.UNIVERSE_MODE,
        },
        # Said on the board itself, not only in a doc nobody opens. The
        # measured clause is SERVED from growth.screen_measured (2026-10-12:
        # the 100/100 screen was measured 2026-09-21, cell G100) — never
        # retyped here.
        "disclaimer": (
            "Discovery list, NOT a signal. " + _sm.screen_clause() + " No "
            "market-cap floor here (your call) — rows the trading engine will "
            "refuse to buy say so in their own warnings."
        ),
        # The full measured record for the board's own fold (the clause above
        # is the short form). Cell G100 = every member; the arrivals line is
        # cell G100_ARRIVE — two cells, served apart, never concatenated.
        "screen_measured": {
            "headline": _sm.screen_headline(),
            "body": _sm.screen_line(),
            "run_date": _sm.SCREEN_MEASURED["run_date"],
            "cell": _sm.SCREEN_MEASURED["cell"],
            "doc": _sm.SCREEN_MEASURED["doc"],
        },
    })


def _board_payload() -> dict:
    """The sync body of GET /growth/board — Mongo reads included — so the
    handler can run it OFF the event loop (2026-10-12; the 09-30 HTTP 524 was
    a blocked loop)."""
    return _payload(T.board() or {})


@router.get("/growth/board")
async def growth_board():
    """The stored board. 2026-12-30: a board with rows also carries `rvol` beside them (rvol_obs.serve.attach: relative
    volume of the last completed session for EVERY member, stored bars only). `_board_payload` itself is unchanged — the
    Long Term page reads it."""
    from rvol_obs import serve as RV
    payload = await asyncio.to_thread(_board_payload)
    return JSONResponse(await asyncio.to_thread(RV.attach, "growth", payload))


@router.post("/growth/refresh")
async def growth_refresh(limit: int = Query(T.MAX_ROWS, ge=1, le=1000)):
    """Rebuild the board now. The weekly cron calls the same function. Carries `rvol` like the GET (2026-12-30)."""
    from rvol_obs import serve as RV
    return JSONResponse(RV.attach("growth", _payload(T.build(limit=limit))))


def _tags_payload() -> dict:
    """The board as a SYMBOL -> tag map, for the 🚀 chip on every other board.

    Ajay 2026-09-11: "I am hoping this new list will be considerd in all chart
    maps. Like in Deep demand scan." Every Chart Maps tile board renders through
    one component, so one small map lights them all up — a name already on his
    demand / VCP / breaking board shows that it is ALSO a 100/100 grower.

    Deliberately tiny: symbol -> {sales, eps, refused}. The chip is a POINTER to
    the growth board, not a second copy of it, so the boards can never drift
    into disagreeing about what qualifies.

    The sync body of GET /growth/tags (two Mongo reads: the board doc and the
    ledger, plus the membership snapshot) — run under `asyncio.to_thread` by
    the handler, never on the event loop."""
    rows = (T.board() or {}).get("rows") or []
    tags = {}
    for r in rows:
        sym = r.get("symbol")
        if not sym:
            continue
        tags[sym] = {
            "sales": r.get("sales_growth_pct"),
            "eps": r.get("q_eps_growth_pct"),
            # True when the trading engine will refuse it (sub-$2 or a known
            # sub-$700M cap) — the chip must not make such a name look clean
            # just because its sales are good.
            "refused": _arr.refused(r),
        }
    # ✨ Arrivals ride the map every chip-bearing Chart Maps tab already fetches
    # once per page, so the strip costs no extra request there. Same guard as
    # `_payload`: a failing ledger read can never take the chip map down.
    arr = []
    try:
        arr = _arr.attach(rows)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: arrivals attach failed: %s", exc)
    # 🔗 Same per-tab membership read and same guard as `_payload`.
    try:
        from chart_maps import membership as _mem
        _mem.attach_also_on(arr)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("growth: membership attach failed: %s", exc)
    return _scrub({"n": len(tags), "tags": tags, **_arr.summary(arr)})


@router.get("/growth/tags")
async def growth_tags():
    """The 🚀 chip map + ✨ arrivals for every Chart Maps tab — see
    `_tags_payload`. Off the event loop (the `chart_maps/api.py` pattern)."""
    return JSONResponse(await asyncio.to_thread(_tags_payload))


@router.get("/growth/at-demand")
async def growth_at_demand():
    """Which board names are at demand with an intact floor RIGHT NOW — the
    same list the 🚀 growth_demand_alert kind pushes from. Read-only: this
    sends nothing and writes no dedupe state."""
    items = A.candidates()
    return JSONResponse(_scrub({
        "n": len(items),
        "kind": A.KIND,
        "items": [{"symbol": i["row"]["symbol"],
                   "sales_growth_pct": i["row"].get("sales_growth_pct"),
                   "q_eps_growth_pct": i["row"].get("q_eps_growth_pct"),
                   "price": i["row"].get("price"),
                   "band": i["band"],
                   "room": i["room"],
                   "warnings": i["row"].get("warnings") or []}
                  for i in items],
    }))
