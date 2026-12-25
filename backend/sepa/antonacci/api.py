"""Antonacci tab: the read-only route (spec antonacci 2026-12-24 §3, WP-I). The router line in `main.py` is WP-K's.

  GET /sepa/antonacci   switch off (`ANTONACCI_ON`, False, read at call time) -> {"state": "off"}; nothing is read
                        and the build module is not even imported. Switch on -> the board (`build.build_reply`),
                        built in a worker thread. `industry_filter` (default off) adds "beats its industry ETF" as an
                        extra gate; the industry comparison is shown either way.

  GET /sepa/antonacci/timing/{symbol}   (P5, 2026-12-25: his pick "Strategy frame + timing tab") the swing card's
                        second tab, read LAZILY (the page asks only when the tab opens): one session of 5-minute bars from
                        04:00 ET for timing only, with the daily card's pivot / SST stop / channel stop COPIED from the
                        same build (`build.timing_reply`). Same switch: off -> {"state": "off"}, nothing read or imported.
                        `industry_filter` (default off, refix 2026-12-25): the board is rebuilt with the caller's filter,
                        so a card shown with the filter on finds its own timing.

  GET /sepa/antonacci/fund/{symbol}     (2026-12-25, the display-only "Trending funds" list) one fund's daily chart, read
                        LAZILY (only when its row is tapped), so the board reply stays small (`build.fund_chart_reply`).
                        Same switch. Only a fund of `fund_groups.json`; any other symbol is a named refusal.

  GET /sepa/antonacci/stock/{symbol}    (2026-12-25, the watch-only "Top 10 to watch" list) one listed stock's daily
                        chart, read LAZILY (only when its row is opened; `build.stock_chart_reply`). Same switch. Only a
                        stock on the current list; any other symbol is a named refusal. No minute bars.

Signed-out requests are refused like the neighbouring /sepa routes (`auth.current_user_email`). NaN never reaches a
reply (SEPA Short Term's `clean`, imported). Never writes, pushes or trades.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from auth import current_user_email
from sepa.antonacci import constants as K

router = APIRouter()

OFF = {"state": "off"}


def antonacci_reply(*, now: Optional[datetime] = None, industry_filter: bool = False, readers=None) -> dict:
    """The body of GET /sepa/antonacci (sync; the route runs it in a thread)."""
    if not K.antonacci_on():
        return dict(OFF)
    from sepa.antonacci import build as BLD
    from sepa.short_term.api import clean
    return clean(BLD.build_reply(now=now, industry_filter=bool(industry_filter), readers=readers))


@router.get("/sepa/antonacci")
async def sepa_antonacci(
    industry_filter: bool = Query(False, description="also require beating the industry ETF (default off)"),
    email: str = Depends(current_user_email),
):
    """Antonacci industry trends: research, unmeasured, no proven edge. Read-only."""
    if not K.antonacci_on():
        return JSONResponse(dict(OFF))
    body = await asyncio.to_thread(antonacci_reply, industry_filter=industry_filter)
    return JSONResponse(body)


def antonacci_timing_reply(symbol: str, *, now: Optional[datetime] = None, readers=None, load_day=None,
                           sessions=None, industry_filter: bool = False) -> dict:
    """The body of GET /sepa/antonacci/timing/{symbol} (sync; the route runs it in a thread)."""
    if not K.antonacci_on():
        return dict(OFF)
    from sepa.antonacci import build as BLD
    from sepa.short_term.api import clean
    return clean(BLD.timing_reply(symbol, now=now, readers=readers, load_day=load_day, sessions=sessions,
                                  industry_filter=bool(industry_filter)))


@router.get("/sepa/antonacci/timing/{symbol}")
async def sepa_antonacci_timing(
    symbol: str,
    industry_filter: bool = Query(False, description="the board's industry filter, as the card was shown (default off)"),
    email: str = Depends(current_user_email),
):
    """A swing card's 5-minute timing tab: timing only, levels copied from the daily frame. Read-only."""
    if not K.antonacci_on():
        return JSONResponse(dict(OFF))
    body = await asyncio.to_thread(antonacci_timing_reply, symbol, industry_filter=industry_filter)
    return JSONResponse(body)


def antonacci_fund_reply(symbol: str, *, now: Optional[datetime] = None, readers=None) -> dict:
    """The body of GET /sepa/antonacci/fund/{symbol} (sync; the route runs it in a thread)."""
    if not K.antonacci_on():
        return dict(OFF)
    from sepa.antonacci import build as BLD
    from sepa.short_term.api import clean
    return clean(BLD.fund_chart_reply(symbol, now=now, readers=readers))


@router.get("/sepa/antonacci/fund/{symbol}")
async def sepa_antonacci_fund(symbol: str, email: str = Depends(current_user_email)):
    """One fund's daily chart from the display-only "Trending funds" list. Cached bars only. Read-only."""
    if not K.antonacci_on():
        return JSONResponse(dict(OFF))
    body = await asyncio.to_thread(antonacci_fund_reply, symbol)
    return JSONResponse(body)


def antonacci_stock_reply(symbol: str, *, now: Optional[datetime] = None, readers=None) -> dict:
    """The body of GET /sepa/antonacci/stock/{symbol} (sync; the route runs it in a thread)."""
    if not K.antonacci_on():
        return dict(OFF)
    from sepa.antonacci import build as BLD
    from sepa.short_term.api import clean
    return clean(BLD.stock_chart_reply(symbol, now=now, readers=readers))


@router.get("/sepa/antonacci/stock/{symbol}")
async def sepa_antonacci_stock(symbol: str, email: str = Depends(current_user_email)):
    """One stock's daily chart from the watch-only "Top 10 to watch" list. Cached daily bars only. Read-only."""
    if not K.antonacci_on():
        return JSONResponse(dict(OFF))
    body = await asyncio.to_thread(antonacci_stock_reply, symbol)
    return JSONResponse(body)


__all__ = ["router", "antonacci_reply", "antonacci_timing_reply", "antonacci_fund_reply", "antonacci_stock_reply", "OFF"]
