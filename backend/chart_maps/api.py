"""Chart Maps API — one read-only board endpoint per tab.

Read-only by construction with TWO exceptions: POST /chart-maps/gajjala/scan
(owner-only, 2026-10-15) starts one Gajjala pass in a SUBPROCESS and answers at
once — no GET here ever starts a scan (POST /chart-maps/gajjala-1m/scan, the
1-minute page's, 2026-10-27, and POST /chart-maps/luk/scan, 🥇 Luk's owner scan
now, 2026-11-11, the same; POST /chart-maps/bnf-dip/scan, 🇯🇵 BNF's owner scan now,
2026-12-10, starts the tab's own in-process build of cached closed bars — no write; POST /chart-maps/luk-modified/scan and
/intraday, the LUK-MODIFIED research tab's, 2026-12-31: the scan is a subprocess over saved bars that writes its own collections);
and the owner's 🚫 broker list (POST /
DELETE /chart-maps/gajjala/broker-flags — one gajjala_state doc, 2026-10-17,
DECISIONS12 D5), the primary admin's own edit and nobody else's. The demand tab warms in the background
and answers `warming: true` immediately, so a page load cannot sit behind a
multi-minute universe pass.

POST /chart-maps/live is a READ — the POST only carries the symbol list; it
writes nothing (chart_maps/live_card.py).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from auth import current_user_email, maybe_current_user
from . import board as board_mod
from . import ema_frames as ema_frames_mod
from . import support as support_mod
from .gajjala import constants as gajjala_consts
from .gajjala import card_frames as gajjala_card_frames   # 🚩 2026-11-16 — the card's three-chart view (route path only)
from . import tvc_bars                                     # ⇄ 2026-12-06 — the TV-style chart's bars (path + gate only)

log = logging.getLogger("chart_maps.api")
router = APIRouter(tags=["chart-maps"])


@router.get("/chart-maps")
async def chart_maps(
    tab: str = Query("vcp", description="vcp | topping | zones | supply | ict | "
                                        "deep_demand | gabbar | zero_dte | "
                                        "earnings | winners | keltner | amd | "
                                        "ipo | key_levels | dual_momentum | "
                                        "ath | resiliency | fallen | drop10 | "
                                        "high_beta | doji_sweep | "
                                        "golden_cross"),
    limit: int = Query(board_mod.LIMIT_DEFAULT, ge=1, le=board_mod.LIMIT_MAX),
    days: int = Query(board_mod.BARS_DEFAULT, ge=20, le=board_mod.BARS_MAX),
    universe: str = Query("full",
                          description="zones + supply tabs — one universe since "
                                      "2026-08-25: the SEPA `full` alias. Legacy "
                                      "keys (sp1500_plus, sp500, qqq, ...) fold "
                                      "into it server-side."),
    level: str = Query("all",
                       description="gabbar tab only — measure against one band "
                                   "type: all (default) | aggressive | "
                                   "conservative 1 | conservative 2"),
    levels: str = Query("all",
                        description="deep_demand tab only — which ARRIVAL "
                                    "levels to show: all (default) or a "
                                    "comma list of levels, e.g. '3,4' or '4'. "
                                    "Ajay 2026-09-16: 'can you do level 4 and "
                                    "give me filters for that'. Parsed by "
                                    "supply_demand.deep_demand.parse_levels, "
                                    "which FAILS OPEN — an unknown or "
                                    "out-of-range spec serves the full board, "
                                    "never an empty one. Distinct from "
                                    "`level` (singular) above, which is the "
                                    "gabbar tab's band TYPE."),
    phase: str = Query("",
                       description="zones + deep_demand tabs — reached "
                                   "(default: price back inside the band) | "
                                   "approaching (price still above it, close, "
                                   "and falling toward it). Ajay 2026-08-31: "
                                   "'I need the ones that are about to reach "
                                   "and catch them'."),
    target: str = Query("zone",
                        description="zones tab, approaching phase only — which "
                                    "level the approach is measured to: zone "
                                    "(default, the tested demand band) | "
                                    "order_block (a fresh SMC order block; "
                                    "uncited convention)."),
    touching_only: bool = Query(False,
                                description="gabbar tab only — true hides names "
                                            "more than NEAR_PCT from every "
                                            "measured band; default false shows "
                                            "the full distance ladder, in-band "
                                            "first (flipped 2026-08-27)."),
    themes_first: bool = Query(board_mod.THEMES_FIRST_DEFAULT,
                               description="lead with quantum/nuclear/robotics/AI-semis "
                                           "names — OFF by default since 2026-08-17"),
    pattern: Optional[str] = Query(None, description="winners tab only — filter to one pattern"),
    source: str = Query("pattern", description="winners tab only — pattern | zone"),
    minervini_only: bool = Query(False,
                                 description="winners tab only — SEPA qualifiers at the time"),
    flight: str = Query("", description="amd tab — live state filter: "
                                       "sweeping | reclaimed | holding, comma "
                                       "list. Empty = every state."),
    grades: str = Query("", description="amd / keltner tabs — comma list of "
                                       "grades to show, or 'all'. Empty = the "
                                       "turning grade only, as before."),
    dm: str = Query("", description="dual_momentum tab only — comma list of filters "
                                     "amd,zone,level; a leader passing ANY ticked one shows "
                                     "(dm_mode=all: every ticked one must pass). "
                                     "Unknown tokens are ignored; empty = no filter. Ajay "
                                     "2026-09-29: 'Can you add AMD raided and near demand "
                                     "zone and near lower Key level filters to dual "
                                     "momentum please'."),
    dm_mode: str = Query("", description="dual_momentum tab only — how the ticked dm boxes "
                                          "combine: 'all' = every ticked box must pass; "
                                          "absent or anything else = any ticked box (the "
                                          "default). Ajay 2026-09-29: 'How can I see all of "
                                          "these? at the same time? is there a check box "
                                          "selection?'"),
    uv: str = Query("", description="undervalue tab only — which view: 'peers' = 🏷️ vs "
                                     "peers (P/S against the industry median, whole scan); "
                                     "absent or anything else = the 💎 P/S ÷ growth board "
                                     "(default, unchanged). Ajay 2026-09-29: 'create me "
                                     "another tab where valuations are wrong …' then 'Use "
                                     "the same tab actually'."),
    res: str = Query("", description="resiliency tab only — comma list of boxes "
                                      "t1,t2,eod,pre; a name passing ANY ticked one shows "
                                      "(res_mode=all: every ticked one must pass). Unknown "
                                      "tokens are ignored; empty = no box. Ajay 2026-09-30: "
                                      "'Can you build me a new tab- Resileincy. This is to help "
                                      "me with #1 - Stocks that are not going to by more than "
                                      "0.5% during a T1 event like FOMC or any others like "
                                      "todays Inflation and GDP track T2s as well. #3 - Tape is "
                                      "positive and bullish EOD or Pre market. but volume has "
                                      "to be accounted for. We have all of this data already.'"),
    depth: str = Query("", description="fallen tab only — the depth view: 40 (default) | 50 | "
                                        "60 | 70 — a view over the listed names, never below "
                                        "the tab's threshold; unknown values serve the "
                                        "default."),
    res_mode: str = Query("", description="resiliency tab only — how the ticked res boxes "
                                           "combine: 'all' = every ticked box must pass; absent "
                                           "or anything else = any ticked box (the default)."),
    hb: str = Query("", description="high_beta tab only — comma list of boxes "
                                     "b15,b20,top20,qqq,d5; a name passing ANY ticked one shows "
                                     "(hb_mode=all: every ticked one must pass). Unknown tokens "
                                     "are ignored; empty = no box. Ajay 2026-10-14: 'Can you "
                                     "build me a category or filter for High Beta stocks in "
                                     "Resilient and make a scan there were all down today "
                                     "especially a qqq series. Can you please make sure you do a "
                                     "full scan.' — then 'give me all 3 categories'."),
    hb_mode: str = Query("", description="high_beta tab only — how the ticked hb boxes "
                                          "combine: 'all' = every ticked box must pass; absent "
                                          "or anything else = any ticked box (the default)."),
    hb_all: bool = Query(False, description="high_beta tab only — true lists every High-Beta "
                                            "name (green and unread after the red ones); "
                                            "default false = the red names only. Ajay "
                                            "2026-10-14: 'Can you create a new tab for High "
                                            "Beta stocks'."),
    hb_dir: str = Query("", description="high_beta tab only — the direction of the active "
                                         "column sort: asc | desc; absent = that column's "
                                         "own first direction (Today and Next ER open "
                                         "lowest/soonest first, Symbol A→Z, every other "
                                         "column highest first). Ajay 2026-10-14: 'Can you "
                                         "add sort function on the headers …'."),
    dj: str = Query("", description="doji_sweep tab only — comma list of chips w52_40,w52_60,w52_70,ath_60,mas,reclaimed; "
                                     "every ticked chip must pass (Ajay 2026-10-16: 'Yes, any read; chips narrow'). Unknown "
                                     "tokens are ignored; empty = no chip. Ajay 2026-10-16: 'create me a new tab for Doji "
                                     "candle after a sweep. For any stocks after a down trend. May be from all chart maps "
                                     "especially on the 60% 70% down stocks'."),
    dj_body: str = Query("", description="doji_sweep tab only — the doji body view: 5 (default, the house doji — the body "
                                          "under 5% of the day's range) | 10 (under 10%); unknown values serve the default."),
    min_tier: Optional[str] = Query(None,
                                    description="liquidity floor by 50-day avg $ volume: "
                                                "deep (>=$50M) | ok (>=$10M, the default) | "
                                                "thin (>=$2M) | any (the 🎢 high_beta default, "
                                                "Ajay 2026-10-14). Same scale as the Back in "
                                                "Demand tiers."),
    sort: str = Query(board_mod.DEFAULT_SORT,
                      description="theme (default) | volume | rvol | turnover | "
                                  "avg_turnover | conviction | rs | change. Applied "
                                  "BEFORE the per-theme cap and the bar fetch, so it "
                                  "ranks every match rather than reordering the page."),
    bias: str = Query("all", description="all | bullish | bearish (ict)"),
    micro: str = Query("60m", description="60m | 15m (ict micro timeframe)"),
    min_room: Optional[float] = Query(None, ge=0, le=50,
                                      description="zones + deep_demand tabs only — hide "
                                                  "tiles with less than this % of room "
                                                  "from the LIVE print to the first "
                                                  "unbroken band overhead; 0 = off; omit "
                                                  "for the house default (alert_gates."
                                                  "ALERT_MIN_ROOM_PCT, 5.0). Ajay "
                                                  "2026-09-05: 'stocks that have more "
                                                  "room atleast >5%'. Other tabs ignore it."),
    studies: bool = Query(False,
                          description="append the AMD / Fibonacci / mean-reversion "
                                      "overlays (Ajay 2026-09-12). Default FALSE: "
                                      "they are uncited, unmeasured, gate nothing, "
                                      "and are off in the UI by default — the "
                                      "frontend asks for them only when one of the "
                                      "three checkboxes is on."),
    email: Optional[str] = Depends(maybe_current_user),
):
    """Chart-ready tiles for one tab.

    Every argument is coerced inside `board()` rather than trusted here: these
    handlers get called directly in the container for smoke tests, and FastAPI
    resolves `Query(...)` defaults at REQUEST time, so a direct call receives
    the Query OBJECT — which is truthy and has no `.lower()`. That bug shipped
    twice on the demand board (2026-08-14); the coercion lives in one place now.

    📰 `email` (LAST, 2026-12-20) is read ONLY through `_news_overnight_reader`: the view's reader gets the
    overnight-news chip on a COPY of the board (news_overnight_chip.with_chips — board()'s objects, memoised across
    requests, are never written). A direct call passes the Depends OBJECT = a non-reader. Display only.
    """
    reader = isinstance(email, str) and bool(email) and _news_overnight_reader(email)

    def _run():
        out = board_mod.board(
            tab=tab if isinstance(tab, str) else "vcp",
            limit=limit if isinstance(limit, int) else board_mod.LIMIT_DEFAULT,
            days=days if isinstance(days, int) else board_mod.BARS_DEFAULT,
            source=source if isinstance(source, str) else "pattern",
        minervini_only=minervini_only if isinstance(minervini_only, bool) else False,
        universe=universe if isinstance(universe, str) else "sp1500_plus",
            themes_first=themes_first if isinstance(themes_first, bool) else board_mod.THEMES_FIRST_DEFAULT,
            pattern=pattern if isinstance(pattern, str) else None,
            sort=sort if isinstance(sort, str) else board_mod.DEFAULT_SORT,
            min_tier=min_tier if isinstance(min_tier, str) and min_tier else board_mod.default_min_tier(tab),
            level=level if isinstance(level, str) else "all",
            levels=levels if isinstance(levels, str) else "all",
            touching_only=touching_only if isinstance(touching_only, bool) else False,
            phase=phase if isinstance(phase, str) else "",
            target=target if isinstance(target, str) else "zone",
            bias=bias if isinstance(bias, str) else "all",
            micro=micro if isinstance(micro, str) else "60m",
            grades=(grades if isinstance(grades, str) and grades.strip() else None),
            flight=(flight if isinstance(flight, str) and flight.strip() else None),
            dm=(dm if isinstance(dm, str) and dm.strip() else None),
            dm_mode=(dm_mode if isinstance(dm_mode, str) and dm_mode.strip() else None),
            uv=(uv if isinstance(uv, str) and uv.strip() else None),
            res=(res if isinstance(res, str) and res.strip() else None),
            res_mode=(res_mode if isinstance(res_mode, str) and res_mode.strip() else None),
            depth=(depth if isinstance(depth, str) and depth.strip() else None),
            hb=(hb if isinstance(hb, str) and hb.strip() else None),
            hb_mode=(hb_mode if isinstance(hb_mode, str) and hb_mode.strip() else None),
            hb_all=hb_all is True,
            hb_dir=(hb_dir if isinstance(hb_dir, str) and hb_dir.strip() else None),
            dj=(dj if isinstance(dj, str) and dj.strip() else None),
            dj_body=(dj_body if isinstance(dj_body, str) and dj_body.strip() else None),
            studies=studies is True,
            min_room=(float(min_room) if isinstance(min_room, (int, float))
                      and not isinstance(min_room, bool) else None),
        )
        if reader:
            try:
                from . import news_overnight_chip as NOCH
                out = NOCH.with_chips(out)[0]            # ONE Mongo read; a NEW dict when a tile matched — board()'s objects are never written  [fixed: C5]
            except Exception as exc:                     # noqa: BLE001 — a chip never breaks a board
                log.debug("chart-maps: overnight news chip skipped: %s", exc)
        return out

    return JSONResponse(await asyncio.to_thread(_run))


def _feed_view() -> tuple:
    """(word, state) of the ONE Massive socket, served verbatim through the feed's own `live_feed.state_word()` (the
    one served feed word — `feed_state` itself never carries them); (None, None) when the feed module is absent or
    raises."""
    try:
        import live_feed                                     # lazy: the api process owns the socket
        state, word = live_feed.state_word()
    except Exception as exc:                                 # noqa: BLE001
        log.debug("chart-maps/live: feed state unavailable: %s", exc)
        return None, None
    return (word if isinstance(word, str) and word.strip() else None,
            state if isinstance(state, str) and state.strip() else None)


def _inject_vs_fn() -> None:
    """🚩 GG LIVE (2026-11-09): hand the poll's OWN vs-words function (live_card.live_vs — the same object the route's
    compose calls) to the `gajjala.update` producer, which may not import the card module (the 2026-10-21 import
    guard over chart_maps/gajjala). One engine, injected; never raises."""
    try:
        from . import live_card as LC
        from .gajjala import live_events as LE
        LE.set_vs_fn(LC.live_vs)
    except Exception as exc:                                 # noqa: BLE001 — the streamed words are display only
        log.debug("chart-maps/live: vs injection failed: %s", exc)


_inject_vs_fn()                                              # once at import (main mounts this router before the hub runs)


def _stream_interest(variant, syms: list, levels) -> dict:
    """🚩 GG LIVE §3.5 (2026-11-09, Ajay: "same for reuglar Gajjlas tab as well need it to be more live"): register
    this board's live interest with the hub (live_hub.register_interest, a lazy import) → `{"on", "word", "state"}`.
    `word` / `state` = the hub's served pair (live_feed.state_word), else the feed's own (`live` | `kicked` | `down` |
    `quiet` | `off`) so the board prints the word only when degraded. Any failure → `on: false` with the feed's word."""
    word, state = _feed_view()
    _inject_vs_fn()                                          # idempotent: the same function object every time
    try:
        import live_hub                                      # lazy: the hub lives in the api process (WP-A)
        res = live_hub.register_interest(variant, syms, levels)
    except Exception as exc:                                 # noqa: BLE001 — the poll answers either way
        log.debug("chart-maps/live: stream interest failed: %s", exc)
        return {"on": False, "word": word, "state": state}
    res = res if isinstance(res, dict) else {}
    w, st = res.get("word"), res.get("state")
    return {"on": res.get("on") is True, "word": w if isinstance(w, str) and w.strip() else word,
            "state": st if isinstance(st, str) and st.strip() else state}


@router.post("/chart-maps/live")
async def chart_maps_live(payload: Any = Body(None)):
    """🔴 The live card overlay (Ajay 2026-10-16: "actual price is this  above
    but it stale value"): the cards on screen post their symbols every 30 s and
    get back each card's today candle + now line, composed by the board's own
    helpers in chart_maps/live_card.py. One snapshot call, one cached-frames
    find; nothing is written. Above the snapshot chunk the read is refused
    whole (413) — never a partial cut.

    🔴 2026-10-21 (BUILD_SPEC20 D2, Ajay: "If something is Potential add min on
    min for pricing …"): an OPTIONAL `levels` {SYM: {trigger, stop, tf}} — the
    numbers the 🚩 tab already served — adds display-only `vs` words per quote.
    A malformed `levels` is ignored (never a 422); the body's 422 / 413 rules
    are unchanged.

    🚩 2026-11-09 (GG LIVE §3.5): an OPTIONAL `"stream": true` + `"variant"` registers the board's live interest with
    the hub on the event loop BEFORE the read (`_stream_interest`) and adds `"stream": {"on", "word", "state"}`; the
    prices then arrive as `gajjala.update` events (chart_maps/gajjala/live_events.py). Without `stream` the answer is
    byte-identical to before (tests/test_gajjala_live_events_2026_11_09.py)."""
    from . import live_card as LC
    syms_in = payload.get("symbols") if isinstance(payload, dict) else None
    if not isinstance(syms_in, list):
        return JSONResponse({"detail": LC.BAD_BODY_TEXT}, status_code=422)
    syms = LC.normalize(syms_in)
    if len(syms) > LC.cap():
        return JSONResponse({"detail": LC.too_many_text(len(syms), LC.cap())}, status_code=413)
    levels = payload.get("levels")
    levels = levels if isinstance(levels, dict) else None
    if payload.get("stream") is not True:                    # no `stream` → today's answer, byte for byte
        return JSONResponse(await asyncio.to_thread(LC.compose, syms, levels=levels))
    stream = _stream_interest(payload.get("variant"), syms, levels)   # on the event loop, BEFORE the read
    out = await asyncio.to_thread(LC.compose, syms, levels=levels)
    out["stream"] = stream
    return JSONResponse(out)


@router.get("/chart-maps/high-beta/watch")
async def chart_maps_high_beta_watch():
    """🎢 The High-Beta tape-burst watch list (Ajay 2026-10-14: "High-Beta tab
    names + all Chart Maps names"), read by the cron process over HTTP.

    Read off the tab's memo ONLY (`board.high_beta_watch`): a cold memo answers
    `{"warming": true, "symbols": []}` and starts the ONE warm thread here, in
    the api process; a second GET while it runs starts nothing. Never scans on
    the request path beyond that memo. Display data — gates nothing."""
    return JSONResponse(await asyncio.to_thread(board_mod.high_beta_watch))


@router.get("/chart-maps/support")
async def chart_maps_support(
    symbol: str = Query("", description="any US ticker — the tab searches "
                                        "/symbol-search for it"),
    window: str = Query(support_mod.DEFAULT_WINDOW,
                        description="zoom the structure is read at: "
                                    "1w | 2w | 1m | 3m | 6m | 1y | 2y | 3y "
                                    "| 5y | all"),
    tf: str = Query(support_mod.TF_DEFAULT,
                    description="bar timeframe the chart is drawn on: "
                                "1min | 5m_today | 24h | 15m | 60m | daily | weekly"),
    studies: bool = Query(False,
                          description="append the AMD / Fibonacci / "
                                      "mean-reversion / Keltner study overlays"),
):
    """Support + overhead levels for ONE ticker at one zoom.

    Unlike the board tabs this computes on request — there is no universe pass
    behind it, just `price_zones` over a 2y frame, so it answers in the time of
    one price load.

    Both arguments are coerced inside the module for the same reason `board()`
    coerces its own: these handlers get called directly in the container for
    smoke tests, and a direct call receives the `Query` OBJECT, which is truthy
    and has no `.lower()`.
    """
    def _run():
        res = support_mod.for_symbol(
            symbol if isinstance(symbol, str) else "",
            window if isinstance(window, str) else support_mod.DEFAULT_WINDOW,
            tf if isinstance(tf, str) else support_mod.TF_DEFAULT,
        )
        # Extended hours (Ajay 2026-09-08, ORCL): the tile's `now` line moves
        # to the live print and says which tape — the same overlay every
        # board tab gets at the end of board().
        tile = res.get("tile") if isinstance(res, dict) else None
        if isinstance(tile, dict):
            # ONE live fan-out for the one tile, shared by the now-line and
            # the 🎯 read (2026-09-15) exactly as board() shares it.
            try:
                live = board_mod._live_snapshot([tile])
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/support: live snapshot failed: %s", exc)
                live = {}
            try:
                board_mod.attach_live_now([tile], res, live=live)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/support: live now-line failed: %s", exc)
            # 🎯 ENTERABLE on the Support tab: one symbol, so the page shows the
            # chip and never hides the row (the filter is a Chart Maps grid
            # control). Same read, same live print, after the now-line.
            try:
                from supply_demand import enterable as EN
                board_mod.attach_enterable([tile], kind=EN.KIND_DEMAND, live=live)
                res["enterable_kind"] = EN.KIND_DEMAND
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/support: enterable failed: %s", exc)
            # 🪜 BAND STRUCTURE on the Support tab (2026-09-16): one symbol, so
            # there is nothing to order — the page gets the ceiling/floor stat
            # and the banner only. Same read, same live print, after the
            # now-line, exactly as the 🎯 read above.
            #
            # THE BANNER IS SET FIRST, and the attach only runs if it landed
            # (critique m3). Both statements used to sit in ONE try in the
            # other order, so a raise from `measured_verdict()` left the tile
            # carrying the read — the chip renders — and the payload with no
            # verdict, i.e. an UNMEASURED read wearing a validated face on an
            # error path. The chip may never outlive its banner; the banner
            # without a chip is only a tile with no bands, which is a state
            # this page already has.
            try:
                from supply_demand import band_structure as BS
                _bs_kind = BS.kind_for_tab("support")
                res["band_structure_study"] = BS.measured_verdict()
                res["band_structure_kind"] = _bs_kind
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/support: band structure verdict failed: %s", exc)
            else:
                try:
                    board_mod.attach_band_structure([tile], kind=_bs_kind, live=live)
                    # 🪜 COVERAGE (critique J2, 2026-09-16). ONE tile here, so
                    # the note fires exactly when THIS name has no read — the
                    # BTBT case: a position of his the zone store does not
                    # carry drew a tile with no Bands line and no reason, while
                    # the ten row boards served him the read for the same name
                    # on the same day. The sentence is the row boards' own
                    # (`bounce_room.band_structure_no_read_note`, served, never
                    # typed in the TSX) and it distinguishes a name that is
                    # still warming from one under the store's cap floor
                    # (`zone_store.MIN_CAP_USD` — BTBT is under it, so no
                    # refresh can bring it a read). 📁 My holdings reads the
                    # note off this same response, one per position.
                    res["band_structure_coverage"] = board_mod.band_structure_coverage(
                        [tile], kind=_bs_kind)
                except Exception as exc:                    # pragma: no cover
                    log.debug("chart-maps/support: band structure failed: %s", exc)
            # 🔑 KEY LEVELS (2026-09-25), after 🪜 and on the same live row:
            # two lines each way here (the grid draws one), the prior day on
            # the 60m/15m frames and the pre-market high/low on the 5-minute
            # ones. One cached-frames read for the one symbol; the tile's own
            # bars feed the pre-market levels. Display only.
            try:
                from supply_demand import key_levels as KL
                board_mod.attach_key_levels(
                    [tile], res, live=live, frame=res.get("timeframe") or "daily",
                    per_side=KL.SUPPORT_PER_SIDE)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/support: key levels failed: %s", exc)
            # THE BUG AJAY HIT THREE TIMES (2026-09-12): "Still not seeing, AMD
            # or keltners indicators. Whts going on?"
            #
            # The overlay ledger renders the four study groups on EVERY surface
            # that mounts it, because they are declared `always: true` in
            # chartOverlays.ts — so on this tab he saw four checkboxes, ticked
            # them, and nothing drew. It was never a stale tab: this endpoint
            # had no `studies` parameter at all, so the payload could not carry
            # an AMD band or a fib line no matter what the checkbox said. Proven
            # on DBRG: the tile came back with tones {neutral, now, target} and
            # bands {demand, order_block} and nothing else.
            #
            # Same helper the board tabs use, so the two surfaces cannot draw a
            # different Fibonacci for one name. Soft-fails per tile.
            # DAILY ONLY (2026-09-14). The studies are computed from the daily
            # frame; on tf=60m/15m they were painted across an hourly chart
            # at daily prices (CRDO: KC upper 223.51 daily vs 165.0 hourly),
            # and the curves silently vanished because intraday bars carry a
            # time in `t`. Until they are computed on the analysed frame, an
            # intraday tile says so instead of drawing the wrong numbers.
            if studies is True and res.get("timeframe") not in (None, "daily"):
                # The BAR SIZE, not the job name: "not drawn on the The last
                # two weeks chart" is not a sentence (2026-09-23).
                res["studies_note"] = ("AMD / Fibonacci / mean reversion / Keltner "
                                       "are daily-frame studies — not drawn on the "
                                       f"{res.get('timeframe_bar_label') or res.get('timeframe')} chart.")
            elif studies is True:
                try:
                    # `bars_used` is the key the support payload actually
                    # carries. This read `bars`/`days`, which do not exist, so
                    # the zoom cut never ran: the "mean of the visible window"
                    # was a 2-year regression drawn over a 1-month chart, and
                    # every study line was identical at 1m/6m/1y (CRDO,
                    # 2026-09-14). The verdict still reads the full frame.
                    board_mod._attach_studies(
                        {"tiles": [tile]},
                        int((res.get("bars_used") or res.get("bars")
                             or res.get("days") or 0) or 0),
                        raids=True)
                except Exception as exc:                    # pragma: no cover
                    log.debug("chart-maps/support: studies failed: %s", exc)
            # 2026-12-30: ATR9 / ADR9 and today's regular-hours range off the live row above. Numbers only; never raises.
            from sepa import daily_range as DR
            DR.attach_payload(res, live=live)
        return res

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/ema-frames")
async def chart_maps_ema_frames(
    symbol: str = Query("", description="one US ticker"),
    frame: str = Query(ema_frames_mod.DEFAULT_FRAME,
                       description="weekly (default) | monthly — the bar "
                                   "size the 9 EMA is computed on. Ajay "
                                   "2026-09-23: 'a new tab for 9EMA lines on "
                                   "our charts for weekly charts and monthly "
                                   "charts'."),
):
    """〰️ The 9 EMA on WEEKLY or MONTHLY bars, for ONE ticker.

    One cached daily frame, resampled — there is no universe pass behind this
    and no scan is ever started by it. The tab calls it once per name on his
    ⚡ Signals watchlist, exactly as \U0001F4C1 My holdings calls
    /chart-maps/support once per position.

    Both arguments are coerced inside the module, the house rule: these
    handlers get called directly in the container for smoke tests and a direct
    call receives the `Query` OBJECT, which is truthy and has no `.lower()`.
    """
    def _run():
        return ema_frames_mod.build(
            symbol if isinstance(symbol, str) else "",
            frame if isinstance(frame, str) else ema_frames_mod.DEFAULT_FRAME)

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/ema-blink")
async def chart_maps_ema_blink(email: Optional[str] = Depends(maybe_current_user)):
    """🔀 The tab-button dot feed (2026-11-15, SPEC blinker §3.8). Ajay: "On All of the charts and also the tabs I
    need a new blinker to show me EMA uptrends 9 crossing over 21 EMA please.." · "Or atleast closing in on other
    tabs for me".

    ONE served count per Gajjala-family tab (`chart_maps.ema_blink.tab_counts`): projected Mongo reads of the stored
    frames through THE frame builder — never a scan, never a bar fetch, never a write. `n` = the SYMBOLS in the tab's
    store for its session with a card at or near the 9/21 cross on the tab's PRIMARY frame (past the board's cut
    included, the 15-minute toggle excluded) — served as `n_means`. 👀 Watch is the owner's only (ollama_chat.api
    .is_primary_admin of the forwarded X-User-Email; a direct call with the Depends OBJECT is a non-owner). A failing
    tab answers None, never a 500. `refresh_sec` is served (0 outside the pass window / on a closed day).
    Information only — UNMEASURED; nothing here gates, pushes or trades.
    """
    from rotation.api import _scrub
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    from . import ema_blink as EB
    owner = bool(is_primary_admin(email if isinstance(email, str) else ""))

    def _run():
        return _scrub(EB.tab_counts(None, owner=owner))

    return JSONResponse(await asyncio.to_thread(_run))


def _gg_table_live(out: dict, tag: str) -> None:
    """📋 the All strategies table's ONE live fan-out (2026-11-13 on GG5; 2026-11-16 the 1-minute page too — the board turns
    its card poll off on the table, so the row price is this print or the pass's): one snapshot over the rows, then
    all_table.attach_live. A raising snapshot → {} (the pass's price stands); no table → nothing."""
    tbl = out.get("table")
    rows = tbl.get("rows") if isinstance(tbl, dict) else None
    if not rows:
        return
    try:
        live = board_mod._live_snapshot(rows)
    except Exception as exc:
        log.debug("%s: table live snapshot failed: %s", tag, exc)
        live = {}
    from .gajjala import all_table as TBL
    TBL.attach_live(rows, live)


def _gg_emas(out: dict) -> None:
    """2026-12-28, a drawing only: the 9 / 21 / 50 EMA of the 🚩 cards on `ema_overlay`, from ONE prior session, as his
    stored 9 and 21 (Stock Fessor's cards: today only, as theirs). Here and not in GT.build, which the MCP reads. Frame = the tile's own, else the board's, else the
    primary: the rule `tab._tile_frame` follows (a ☀️ / 🌙 tile carries no `tf`). At most one minute-cache find."""
    try:
        from . import ema_overlay as EO
        from .gajjala.variant import GG5
        from .stockfessor import board as SBD
        tiles = [t for t in out.get("tiles") or [] if isinstance(t, dict)]
        if out.get("sub") == gajjala_consts.STOCKFESSOR_SUB:
            SBD.with_emas(tiles)
            return
        asked = [(t, t.get("tf") or out.get("tf")) for t in tiles]
        EO.attach_minutes([(t, tf if tf in GG5.tfs else GG5.primary) for t, tf in asked],
                          prior_sessions=EO.GG_PRIOR_SESSIONS, reader=EO.read_minutes)
    except Exception as exc:                                # noqa: BLE001 - the board as it was
        log.debug("chart-maps/gajjala: ema overlay failed: %s", type(exc).__name__)


def _gg_frame_emas(out: dict) -> None:
    """2026-12-28, a drawing only: the same three on the ⤢ view's frames, all in ONE call. A frame off the 1-minute page's
    own doc is skipped: it holds only the last bars of the day."""
    try:
        from . import ema_overlay as EO
        from .gajjala.variant import GG1
        EO.attach_minutes([(f["tile"], f["tf"]) for f in out.get("frames") or []
                           if (f.get("source") or {}).get("kind") != GG1.key],
                          prior_sessions=EO.GG_PRIOR_SESSIONS, reader=EO.read_minutes)
    except Exception as exc:                                # noqa: BLE001 - the view as it was
        log.debug("chart-maps/gajjala/frames: ema overlay failed: %s", type(exc).__name__)
    from sepa import daily_range as DR                      # 2026-12-30: ATR9 / ADR9, numbers only; never raises
    DR.attach_payload(out)


@router.get("/chart-maps/gajjala")
async def chart_maps_gajjala(
    sub: str = Query("", description="bull_flag (default) | all_strategies (📋 the ranked table, 2026-11-13) | "
                                     "kiss_fly | horizontal_fade | intraday_vcp | "
                                     "reversal_squeeze | premarket | postmarket | playbook | potential | "
                                     "track_record. EMPTY with "
                                     "a `focus` symbol = the server picks the sub the push or the read meant (the served "
                                     "`sub` is authoritative); an unknown value serves the default, never an error."),
    tf: str = Query("", description="5m | 15m — the tile bars (default 5m; 15m for the Horizontal Fade)."),
    focus: str = Query("", description="a symbol to deep-link to (the push url carries it)."),
    sort: str = Query("", description="☀️ Premarket only: volume (default, his ToS sort) | change."),
    limit: int = Query(gajjala_consts.TILE_LIMIT_DEFAULT, ge=1, le=gajjala_consts.TILE_LIMIT_MAX),
    span: str = Query("", description="🏁 Track record only: today | yesterday | 5d (default) | 10d | all — an "
                                      "unknown value serves the default."),
    email: Optional[str] = Depends(maybe_current_user),
):
    """🚩 Gajjala's tab (2026-10-13) — Goverdhan Gajjala's five 5-minute setups over his scanner, ☀️ Premarket,
    🌙 Post-market and 📓 his Playbook. Ajay: "Name the Tab Gajjala's he has multiple strategies..around this."

    Served from Mongo ONLY: the 5-minute cron pass (`chart_maps.gajjala.run`) scans, loads bars and runs the
    detectors; this route reads what it stored (`gajjala.tab.build`) and adds ONE live fan-out for the shown tiles'
    now-line, the Support-route pattern. Never scans and never fetches a bar — except, on 🏁 Track record only, ONE
    1-minute read of today's alerted names (ledger.today_read, memo LEDGER_TODAY_MEMO_SEC, never written; Ajay
    2026-10-16 "keep a new tab to show wins vs losses"). UNMEASURED; nothing here trades.

    Every argument is coerced: a direct call (container smoke test) receives the `Query` OBJECT itself.

    🚫 (2026-10-17, DECISIONS12 D3 / AMENDMENTS12 F1): the owner (ollama_chat.api.is_primary_admin of the forwarded
    X-User-Email — the primary admin only) is served broker_text + broker_flags; anyone else null; a direct call (the
    Depends OBJECT) is a non-owner. A TAG only — every reader gets the same rows.
    """
    from rotation.api import _scrub
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it (AMENDMENTS12 F1)
    from .gajjala import tab as GT
    GC = gajjala_consts
    owner = bool(is_primary_admin(email if isinstance(email, str) else ""))

    def _run():
        lim = limit if isinstance(limit, int) and not isinstance(limit, bool) else GC.TILE_LIMIT_DEFAULT
        sub_s, span_s = (sub if isinstance(sub, str) else ""), (span if isinstance(span, str) else "")
        today = None
        if sub_s.strip().lower() == GC.LEDGER_SUB:                   # 🏁 only — every other sub stays Mongo-only
            try:
                from .gajjala import ledger as LG
                today = LG.today_read(None, span=span_s)
            except Exception as exc:                                # the board serves without it
                log.debug("chart-maps/gajjala: track-record today read failed: %s", exc)
                today = None
        hs = {"asked": False, "rows": {}}               # 🩳 2026-11-30 — the High SI gain read; the now line reuses its rows

        def _hs_live(syms):
            hs["asked"] = True
            rows = board_mod._live_snapshot([{"symbol": s} for s in (syms or [])]) or {}
            hs["rows"] = rows if isinstance(rows, dict) else {}
            return hs["rows"]
        out = GT.build(sub_s,
                       tf=tf if isinstance(tf, str) else "",
                       focus=focus if isinstance(focus, str) else "",
                       sort=sort if isinstance(sort, str) else "",
                       limit=max(1, min(lim, GC.TILE_LIMIT_MAX)),
                       span=span_s, today=today, owner=owner, live_rows=_hs_live)
        _gg_emas(out)
        from sepa import daily_range as DR                  # 2026-12-30: ATR9 / ADR9, numbers only; never raises
        DR.attach_rows(out.get("tiles") or [])
        tiles = out.get("tiles") or []
        if tiles:
            try:
                if hs["asked"]:                             # ONE fan-out per GET — the same rows, cut to the shown tiles
                    shown = {str(t.get("symbol") or "").upper() for t in tiles if isinstance(t, dict)}
                    live = {s: r for s, r in hs["rows"].items() if s in shown}
                else:
                    live = board_mod._live_snapshot(tiles)  # every other sub: as before
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala: live snapshot failed: %s", exc)
                live = {}
            try:
                board_mod.attach_live_now(tiles, out, live=live)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala: live now-line failed: %s", exc)
        _gg_table_live(out, "chart-maps/gajjala")          # 📋 2026-11-13 — ONE fan-out over the table's rows
        return _scrub(out)

    return JSONResponse(await asyncio.to_thread(_run))


@router.post("/chart-maps/gajjala/scan")
async def chart_maps_gajjala_scan(email: str = Depends(current_user_email)):
    """🔄 Scan on open (Ajay 2026-10-15, verbatim: "When ever I open Gajjala's intiate a new scan of stocks.  In that
    moment and if there are any enterable stocks on the top which I see in potential i guess"). OWNER-ONLY — a house
    owner (auth.is_admin_email, the /auth/me is_admin flag; the POST /todos/llm-runner/run precedent): anyone else
    gets the stealth 404 and sees the cron read. Answers at once (gajjala.on_demand.request: started | reused |
    waiting | closed | refused, Mongo reads only); the pass, when one starts, runs in a SUBPROCESS
    (`python -m chart_maps.gajjala.run --on-demand`) with BOTH push gates dry — an open rings no device. This process
    never runs the pass. GET /chart-maps/gajjala stays Mongo-only. A direct call (the `Depends` OBJECT as `email`) is
    a non-owner → 404, never a crash."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from .gajjala import on_demand as OD
    return JSONResponse(_scrub(await asyncio.to_thread(OD.request)))


@router.get("/chart-maps/gajjala/entry-tape")
async def chart_maps_gajjala_entry_tape(
    id: str = Query("", description="a 🏁 A+ row id (ledger_id '…|aplus', or 'REPLAY:…' for a replayed row)"),
    lite: int = Query(0, ge=0, le=1, description="1 = the row's mini tape (t/c/s, every promo_tape.LITE_STRIDE-th bar)"),
):
    """🕰️ (2026-10-16, DECISIONS11 D2) — ONE A+ entry's 5-minute tape for the 🏁 entries timeline: completed days from
    intraday_cache through the house loader (no force), today through the ledger's shared memo, a replayed row from its
    stored bars. Memo LEDGER_TAPE_MEMO_SEC per id. NEVER WRITES a gajjala collection. 404 for an unknown id.
    AMENDMENTS11 F8: lite=1 (the row's mini) never fetches — intraday_cache and the ledger memo only. F19: a raising
    build serves 200 with the fault note (every payload key present), never a 500.
    Every argument is coerced (a direct call receives the Query OBJECT)."""
    from rotation.api import _scrub
    from .gajjala import tape as TP

    def _run():
        _id = id if isinstance(id, str) else ""
        lt = isinstance(lite, int) and not isinstance(lite, bool) and lite == 1
        try:
            p = TP.entry_tape(_id, lite=lt)
        except Exception as exc:                                # F19: never a 500
            log.warning("chart-maps/gajjala/entry-tape: %s failed: %s", _id[:80], type(exc).__name__)
            p = TP.fault_payload(_id, lite=lt)
        if p is None:
            return JSONResponse({"detail": TP.ENTRY_TAPE_WORDS["not_found"]}, status_code=404)
        return JSONResponse(_scrub(p))

    return await asyncio.to_thread(_run)


@router.get("/chart-maps/gajjala/time-windows")
async def chart_maps_gajjala_time_windows():
    """⏰ (2026-11-24) — the two descriptive clock windows the 🚩 page glows in (gajjala.time_windows.build). Ajay:
    "can you add a reminder of that somwhere for me like radiating when we enter those timings". Every number is read
    from the shipped study file; display only — no gate, no push, no record, no trade. The board GET's audience (no
    owner gate — the 🚩 page's own readers; nothing owner-only is served). A closed day → `closed: true`; a missing /
    corrupt study file or any raise → 200 with the fault shape (`state: "fault"`, no windows), never a 500."""
    from rotation.api import _scrub
    from .gajjala import time_windows as TW

    def _run():
        try:
            return TW.build()
        except Exception as exc:                                # never a 500
            log.warning("chart-maps/gajjala/time-windows failed: %s", type(exc).__name__)
            from datetime import datetime
            return TW.fault_payload(datetime.now(TW.ET).date().isoformat(), False, None)

    return JSONResponse(_scrub(await asyncio.to_thread(_run)))


@router.get(gajjala_card_frames.API_PATH)
async def gajjala_card_frames_get(symbol: str, stored: Optional[str] = Query(None)):
    """🚩 Card → the three-chart view (spec ggcard3 §3.1, 2026-11-16; Ajay: "when I click on a card from any of the
    Gajjala I would like us to open the 3 chart extension like in the Watch list" · "instead of 3 mins make it 15 mins
    timeframe"). READ-ONLY: the 15m / 5m / 1m frames off the stored GG5 / GG1 read docs (card_frames.build — two
    find_one reads, no write; 📈 2026-11-18: a 1m frame with no stored bars is built on demand for this ONE symbol by
    the 👀 Watch's builder — one minute fetch), built off the event loop. No owner gate (the cards' own audience). A
    non-ticker → 404 with the served sentence; any other fault → 200 `state: "error"`, never a 500. NaN → null.
    ⤢ 2026-12-29: exactly `?stored=1` → `card_frames.build_stored`, the docs on file only (no minute or daily read, nothing
    queued) and `"stored": true`; any other value is the answer above, unchanged (a STRING on purpose: never a 422)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from rotation.api import _scrub
    CF = gajjala_card_frames
    out = await asyncio.to_thread(CF.build_stored if stored == "1" else CF.build,
                                  symbol if isinstance(symbol, str) else "",
                                  datetime.now(ZoneInfo("America/New_York")))
    if out.get("state") == "bad_symbol":
        return JSONResponse({"detail": CF.BAD_SYMBOL_TEXT}, status_code=404)
    await asyncio.get_running_loop().run_in_executor(None, _gg_frame_emas, out)      # one Mongo find, off the loop
    return JSONResponse(_scrub(out))


@router.get(tvc_bars.API_PATH)
async def chart_maps_tvc_bars(symbol: str, tf: Optional[str] = Query(None), before: Optional[str] = Query(None),
                              email: Optional[str] = Depends(maybe_current_user)):
    """⇄ TV-style chart bars (spec tvchart §3.3, 2026-12-06; Ajay, as relayed: "I want you to hook up our massive data in
    to trader view"). READ-ONLY: Massive's native aggregates read at request time (tvc_bars.body — cache +
    single-flight, built off the event loop). The owner's only by default (tvc_bars.READERS — anyone else, no email, a
    blank header or the Depends OBJECT gets `owner_only`, nothing read). `before` is a STRING on purpose: junk falls back
    to the live window, never a 422. HTTP 200 for every state, never a 500; `Cache-Control: no-store`. GET only."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    hdr = {"Cache-Control": "no-store"}
    if not tvc_bars.reader_ok(email):
        return JSONResponse(tvc_bars.owner_only_payload(), headers=hdr)
    try:
        body = await asyncio.to_thread(tvc_bars.body, symbol, tf, before, datetime.now(ZoneInfo("America/New_York")))
    except Exception as exc:                                    # never a 500
        log.warning("chart-maps/tvc/bars failed: %s", type(exc).__name__)
        body = tvc_bars.fault_body(symbol if isinstance(symbol, str) else "", tf)
    return Response(content=body, media_type="application/json", headers=hdr)


# ── 🚩 Gajjala's 1-minute page (2026-10-27, BUILD_SPEC27 §3.7 / WP-C) ────────────────────────────────────────────────
# Ajay, verbatim: "Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min candles
# please." / "do everything and also add the track record for it from today..". Three routes under the variant's api
# base (chart_maps.gajjala.variant.GG1.api_base) — the SAME handlers' shape over the 1-minute page's store
# (ST.for_variant(GG1)). The 🚩 routes above are untouched; the 🚫 broker list stays ONE list under
# /chart-maps/gajjala/broker-flags and POST /chart-maps/live is shared. That page's alerts were recorded in shadow, never
# sent, 2026-10-27 … 2026-10-28; LIVE since 2026-10-29 (GAJJALA_1M_PUSH_MODE — Ajay: "Only give me Gajjalas chart
# notifications from both tabs"). UNMEASURED.
@router.get("/chart-maps/gajjala-1m")
async def chart_maps_gajjala_1m(
    sub: str = Query("", description="the 🚩 Gajjala's subs (bull_flag default … track_record) — EMPTY with a `focus` "
                                     "symbol = the server picks the sub; an unknown value serves the default."),
    tf: str = Query("", description="1m | 5m — the tile bars (default 1m; 5m for the Horizontal Fade)."),
    focus: str = Query("", description="a symbol to deep-link to."),
    sort: str = Query("", description="☀️ Premarket only: volume (default, his ToS sort) | change."),
    limit: int = Query(gajjala_consts.TILE_LIMIT_DEFAULT, ge=1, le=gajjala_consts.TILE_LIMIT_MAX),
    span: str = Query("", description="🏁 Track record only: today | yesterday | 5d (default) | 10d | all — an "
                                      "unknown value serves the default; no session before the record start is read."),
    email: Optional[str] = Depends(maybe_current_user),
):
    """🚩 Gajjala's 1-minute page — GG's five setups, K1–K11, the A+ claim, the 🧠 potentials, the 📈 track and the 🏁
    Track record read on CLOSED 1-minute bars (the Fade on 5-minute first) by the 1-minute pass. Served from Mongo
    ONLY (`gajjala.tab.build(…, variant=GG1)`) plus the same ONE live fan-out for the shown tiles' now-line; on 🏁 only,
    ONE 1-minute read of today's alerted names (ledger.today_read over the 1-minute store, the shared memo). Every
    argument is coerced (a direct call receives the Query OBJECT). The owner (is_primary_admin) gets the 🚫 tags."""
    from rotation.api import _scrub
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    from .gajjala import store as ST
    from .gajjala import tab as GT
    from .gajjala import variant as V
    GC = gajjala_consts
    owner = bool(is_primary_admin(email if isinstance(email, str) else ""))

    def _run():
        lim = limit if isinstance(limit, int) and not isinstance(limit, bool) else GC.TILE_LIMIT_DEFAULT
        sub_s, span_s = (sub if isinstance(sub, str) else ""), (span if isinstance(span, str) else "")
        focus_s = focus if isinstance(focus, str) else ""
        # ⏹ 2026-11-18 [C3] — the retired page's first landing (no sub, no focus) opens on its 🏁: the ONE helper
        # tab.default_sub (resolve_sub reads it too), so that GET carries the same today read ?sub=track_record would
        eff = GT.default_sub(sub_s, focus_s, V.GG1) or sub_s
        today = None
        if eff.strip().lower() == GC.LEDGER_SUB:                     # 🏁 only — every other sub stays Mongo-only
            try:
                from .gajjala import ledger as LG
                today = LG.today_read(None, span=span_s, store=ST.for_variant(V.GG1))
            except Exception as exc:                                # the board serves without it
                log.debug("chart-maps/gajjala-1m: track-record today read failed: %s", exc)
                today = None
        out = GT.build(sub_s,
                       tf=tf if isinstance(tf, str) else "",
                       focus=focus if isinstance(focus, str) else "",
                       sort=sort if isinstance(sort, str) else "",
                       limit=max(1, min(lim, GC.TILE_LIMIT_MAX)),
                       span=span_s, today=today, owner=owner, variant=V.GG1)
        tiles = out.get("tiles") or []
        if tiles:
            try:
                live = board_mod._live_snapshot(tiles)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala-1m: live snapshot failed: %s", exc)
                live = {}
            try:
                board_mod.attach_live_now(tiles, out, live=live)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala-1m: live now-line failed: %s", exc)
        _gg_table_live(out, "chart-maps/gajjala-1m")       # 📋 2026-11-16 — the 1-minute table's rows, the same fan-out
        return _scrub(out)

    return JSONResponse(await asyncio.to_thread(_run))


@router.post("/chart-maps/gajjala-1m/scan")
async def chart_maps_gajjala_1m_scan(email: str = Depends(current_user_email)):
    """🔄 The 1-minute page's scan on open — OWNER-ONLY (auth.is_admin_email; anyone else the stealth 404, as the 🚩
    POST). Answers at once (gajjala.on_demand.request(variant=GG1) — its own child slot); the pass runs in a
    SUBPROCESS with both push gates dry. This process never runs the pass."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from .gajjala import on_demand as OD
    from .gajjala import variant as V
    return JSONResponse(_scrub(await asyncio.to_thread(lambda: OD.request(variant=V.GG1))))


@router.get("/chart-maps/gajjala-1m/entry-tape")
async def chart_maps_gajjala_1m_entry_tape(
    id: str = Query("", description="a 🏁 A+ row id of the 1-minute page (ledger_id '…|aplus')"),
    lite: int = Query(0, ge=0, le=1, description="1 = the row's mini tape (t/c/s, every promo_tape.LITE_STRIDE-th bar)"),
):
    """🕰️ ONE A+ entry's tape of the 1-minute page — its bars at GG1M_TAPE_TF_MIN (1-minute), capped at
    GG1M_TAPE_BARS_MAX, memo keyed per variant (gajjala.tape.entry_tape over ST.for_variant(GG1)). NEVER WRITES. 404
    for an unknown id; a raising build serves 200 with the fault note."""
    from rotation.api import _scrub
    from .gajjala import store as ST
    from .gajjala import tape as TP
    from .gajjala import variant as V

    def _run():
        _id = id if isinstance(id, str) else ""
        lt = isinstance(lite, int) and not isinstance(lite, bool) and lite == 1
        try:
            p = TP.entry_tape(_id, lite=lt, store=ST.for_variant(V.GG1))
        except Exception as exc:                                # never a 500
            log.warning("chart-maps/gajjala-1m/entry-tape: %s failed: %s", _id[:80], type(exc).__name__)
            p = TP.fault_payload(_id, lite=lt, variant=V.GG1)
        if p is None:
            return JSONResponse({"detail": TP.ENTRY_TAPE_WORDS["not_found"]}, status_code=404)
        return JSONResponse(_scrub(p))

    return await asyncio.to_thread(_run)


# ── 🧪 Gajjala · Audited (2026-11-01, BUILD_SPEC gg-audited §3.7 / WP-D) ─────────────────────────────────────────────
# Ajay, verbatim: "I would like you to create a new tab for Gajjals when you modifiy with audit of End of day..
# Gajjals-Audited  So we can keep track of improvements on this tab". Three routes under the variant's api base
# (chart_maps.gajjala.variant.GGA.api_base) — the SAME handlers' shape as the 1-minute page over the audited store
# (ST.for_variant(GGA)). The audited tab is an OVERLAY on 🚩 Gajjala's own 5-minute pass (no pipeline of its own): its
# scan on open is 🚩's on-open pass (the overlay rides it). Every audited alert is recorded in SHADOW, never sent; every
# audit rule is UNMEASURED. The 🚩 and 1-minute routes above are untouched.
@router.get("/chart-maps/gajjala-audited")
async def chart_maps_gajjala_audited(
    sub: str = Query("", description="the 🚩 Gajjala's subs (bull_flag default … track_record) — EMPTY with a `focus` "
                                     "symbol = the server picks the sub; an unknown value serves the default."),
    tf: str = Query("", description="5m | 15m — the tile bars (default 5m; 15m for the Horizontal Fade)."),
    focus: str = Query("", description="a symbol to deep-link to."),
    sort: str = Query("", description="☀️ Premarket only: volume (default, his ToS sort) | change."),
    limit: int = Query(gajjala_consts.TILE_LIMIT_DEFAULT, ge=1, le=gajjala_consts.TILE_LIMIT_MAX),
    span: str = Query("", description="🏁 Track record only: today | yesterday | 5d (default) | 10d | all — an "
                                      "unknown value serves the default; no session before the record start is read."),
    email: Optional[str] = Depends(maybe_current_user),
):
    """🧪 Gajjala · Audited — 🚩 Gajjala's A+ reads filtered by the audit overlay (the registry in
    chart_maps.gajjala.audited_rules). Served from Mongo ONLY (`gajjala.tab.build(…, variant=GGA)`) plus the same ONE
    live fan-out for the shown tiles' now-line; no today read on any sub (2026-11-05, HIS CALL #28): today's 🚩 rows
    read 'not read yet — graded tonight' on the 🧪 🏁. Every audited alert is recorded in SHADOW, never sent; every
    rule is UNMEASURED. Every argument is coerced (a direct call receives the Query OBJECT). The owner
    (is_primary_admin) gets the 🚫 tags."""
    from rotation.api import _scrub
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    from .gajjala import tab as GT
    from .gajjala import variant as V
    GC = gajjala_consts
    owner = bool(is_primary_admin(email if isinstance(email, str) else ""))

    def _run():
        lim = limit if isinstance(limit, int) and not isinstance(limit, bool) else GC.TILE_LIMIT_DEFAULT
        sub_s, span_s = (sub if isinstance(sub, str) else ""), (span if isinstance(span, str) else "")
        today = None                    # 🧪 2026-11-05 [C2]: no today read on ANY sub — HIS CALL #28 flips one line
        out = GT.build(sub_s,
                       tf=tf if isinstance(tf, str) else "",
                       focus=focus if isinstance(focus, str) else "",
                       sort=sort if isinstance(sort, str) else "",
                       limit=max(1, min(lim, GC.TILE_LIMIT_MAX)),
                       span=span_s, today=today, owner=owner, variant=V.GGA)
        tiles = out.get("tiles") or []
        if tiles:
            try:
                live = board_mod._live_snapshot(tiles)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala-audited: live snapshot failed: %s", exc)
                live = {}
            try:
                board_mod.attach_live_now(tiles, out, live=live)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/gajjala-audited: live now-line failed: %s", exc)
        return _scrub(out)

    return JSONResponse(await asyncio.to_thread(_run))


@router.post("/chart-maps/gajjala-audited/scan")
async def chart_maps_gajjala_audited_scan(email: str = Depends(current_user_email)):
    """🔄 The audited tab's scan on open — OWNER-ONLY (auth.is_admin_email; anyone else the stealth 404, as the 🚩
    POST). The audited tab has no pass of its own: this is 🚩 Gajjala's on-open pass (gajjala.on_demand.request(),
    GG5's child slot — NO variant), and the audit overlay rides it. Both push gates stay dry in that subprocess; the
    audited alerts are recorded in shadow, never sent. This process never runs the pass."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from .gajjala import on_demand as OD
    return JSONResponse(_scrub(await asyncio.to_thread(OD.request)))


@router.get("/chart-maps/gajjala-audited/entry-tape")
async def chart_maps_gajjala_audited_entry_tape(
    id: str = Query("", description="a 🏁 A+ row id of the audited tab (ledger_id '…|aplus')"),
    lite: int = Query(0, ge=0, le=1, description="1 = the row's mini tape (t/c/s, every promo_tape.LITE_STRIDE-th bar)"),
):
    """🕰️ ONE audited A+ entry's tape — its bars at the variant's tape size, memo keyed per variant
    (gajjala.tape.entry_tape over ST.for_variant(GGA)). Recorded in shadow, never sent; UNMEASURED. NEVER WRITES. 404
    for an unknown id; a raising build serves 200 with the fault note."""
    from rotation.api import _scrub
    from .gajjala import store as ST
    from .gajjala import tape as TP
    from .gajjala import variant as V

    def _run():
        _id = id if isinstance(id, str) else ""
        lt = isinstance(lite, int) and not isinstance(lite, bool) and lite == 1
        try:
            p = TP.entry_tape(_id, lite=lt, store=ST.for_variant(V.GGA))
        except Exception as exc:                                # never a 500
            log.warning("chart-maps/gajjala-audited/entry-tape: %s failed: %s", _id[:80], type(exc).__name__)
            p = TP.fault_payload(_id, lite=lt, variant=V.GGA)
        if p is None:
            return JSONResponse({"detail": TP.ENTRY_TAPE_WORDS["not_found"]}, status_code=404)
        return JSONResponse(_scrub(p))

    return await asyncio.to_thread(_run)


# ── 🥇 Luk's (2026-11-01, BUILD SPEC luk-tab §3.11 / WP-C) ─────────────────────────────────────────────────────────
# Ajay, verbatim: "look at other winners of US stocks champion ship and pic the next best one like Gajjala. Implement
# their strategy please if they have online resources. ... I need something like Gajjlala that is exposed". Two GET
# routes under the variant's api base (chart_maps.luk.variant.LUK.api_base): the board (Mongo only + the ONE live
# fan-out for the shown tiles) and one 🏁 row's entry tape. One owner scan POST since 2026-11-11 by his word (Ajay: "Can
# you put an ondeman scan button for Luk' scans too" — HIS CALL #20 answered; the route right after the board). Every
# 🥇 A+ rings his phone since 2026-11-01 by his word (Ajay 2026-11-01: "Lets make it live. also alerts too." —
# LUK_PUSH_MODE live; shadow = recorded, never sent); UNMEASURED. The 🚩 / 1-minute / audited routes above are untouched.
@router.get("/chart-maps/luk")
async def chart_maps_luk(
    sub: str = Query("", description="pullback_reversal (default) | opening_range_high | inside_day_pdh | shorts | "
                                     "premarket | leader | potent | playbook | track_record — EMPTY with a `focus` "
                                     "symbol = the server picks the sub; an unknown value serves the default."),
    span: str = Query("", description="🏁 Track record only: today | yesterday | 5d (default) | 10d | all — an unknown "
                                      "value serves the default; no session before the record start is read."),
    side: str = Query("", description="🏁 Track record only: long (default) | short — an unknown value serves the "
                                      "default."),                      # 2026-12-22 ↓ shorts (display only)
    focus: str = Query("", description="a symbol to deep-link to (its card first)."),
    limit: int = Query(gajjala_consts.TILE_LIMIT_DEFAULT, ge=1, le=gajjala_consts.TILE_LIMIT_MAX),
    email: Optional[str] = Depends(maybe_current_user),
):
    """🥇 Luk's board — Martin Luk's published pullback / opening-range method, built from his own words. Served from
    Mongo ONLY (`luk.tab.build`) plus the same ONE live fan-out for the shown tiles' now-line (each step fenced). Every
    🥇 A+ rings his phone since 2026-11-01 by his word (LUK_PUSH_MODE live; shadow = recorded, never sent); UNMEASURED.
    Public read like the other boards; a raising build serves 200 with the fault note. Every argument is coerced (a direct call receives the Query OBJECT)."""
    from rotation.api import _scrub
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    from .luk import tab as LT
    GC = gajjala_consts
    owner = bool(is_primary_admin(email if isinstance(email, str) else ""))

    def _run():
        lim = limit if isinstance(limit, int) and not isinstance(limit, bool) else GC.TILE_LIMIT_DEFAULT
        sub_s = sub if isinstance(sub, str) else ""
        try:
            out = LT.build(sub_s,
                           span=span if isinstance(span, str) else "",
                           side=side if isinstance(side, str) else "",
                           focus=focus if isinstance(focus, str) else "",
                           limit=max(1, min(lim, GC.TILE_LIMIT_MAX)), owner=owner)
        except Exception as exc:                                    # never a 500
            log.warning("chart-maps/luk: build failed: %s", type(exc).__name__)
            return _scrub(LT.fault_payload(sub_s))
        tiles = out.get("tiles") or []
        try:                                                # 2026-12-28: the 5-min 50 EMA, a drawing; here and not in
            from . import ema_overlay as EO                 # LT.build, which other readers call
            from .luk import card_frames as LCF
            from .luk import constants as LC
            from .luk.variant import LUK
            drawn = [t for t in list(tiles) + list((out.get("ended") or {}).get("tiles") or []) if t.get("bars")]
            EO.attach_minutes([(t, LUK.primary) for t in drawn], prior_sessions=LC.LUK_HOURLY_SESSIONS,
                              reader=EO.read_minutes, labels=LCF.ema_labels(LUK.primary))
        except Exception as exc:                            # noqa: BLE001 - the board as it was
            log.debug("chart-maps/luk: ema overlay failed: %s", type(exc).__name__)
        from sepa import daily_range as DR                  # 2026-12-30: ATR9 / ADR9, numbers only; never raises
        DR.attach_rows([t for t in list(tiles) + list((out.get("ended") or {}).get("tiles") or []) if t.get("bars")])
        if tiles:
            try:
                live = board_mod._live_snapshot(tiles)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/luk: live snapshot failed: %s", exc)
                live = {}
            try:
                board_mod.attach_live_now(tiles, out, live=live)
            except Exception as exc:                        # pragma: no cover
                log.debug("chart-maps/luk: live now-line failed: %s", exc)
        return _scrub(out)

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/luk/tier-boxes")
async def chart_maps_luk_tier_boxes():
    """🥇 Leading / Mediocre / Lagging by sector (Ajay via Dot 2026-12-28). DISPLAY ONLY: saved closed daily bars,
    the saved Luk lists, company labels, splits on file — reads only, no fetch, no write, no live fan-out. Public
    read like the Luk board. LC.LUK_TIER_BOXES_ON False → {"state": "off"}. A raising build serves 200 with the
    `unavailable` payload, never a 500."""
    from rotation.api import _scrub
    from .luk import tier_boxes as TB

    def _run():
        try:
            return _scrub(TB.build())
        except Exception as exc:                                    # never a 500
            log.warning("chart-maps/luk/tier-boxes: build failed: %s", type(exc).__name__)
            return _scrub(TB.unavailable("The tier boxes could not be built. Nothing is placed."))

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/undercut")
async def chart_maps_undercut(cohort: str = Query("", description="luk_pass | golden_cross; anything else = the first"),
                              kind: str = Query("", description="one level's key; anything else = all"),
                              full: int = Query(0, ge=0, le=1, description="1 = every row")):
    """🥇 Undercut and reclaim observations (Ajay via Dot 2026-12-30). DISPLAY ONLY: the rows the cron reader stored,
    at most three reads of one collection. It writes nothing, fetches nothing and never runs the reader. Public read like
    the Luk board. LC.LUK_UNDERCUT_ON False → the off body, nothing read. A raise → the `unavailable` body, never a 500."""
    from rotation.api import _scrub
    from .luk import undercut_view as UV
    co, ki = (x if isinstance(x, str) else "" for x in (cohort, kind))    # a direct call passes the Query objects
    every = isinstance(full, int) and full == 1

    def _run():
        try:
            return _scrub(UV.build(co, ki, every))
        except Exception as exc:                                    # never a 500
            log.warning("chart-maps/undercut: build failed: %s", type(exc).__name__)
            return _scrub(UV.unavailable(UV.FAULT_TEXT))

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/sector-undercuts")
async def chart_maps_sector_undercuts(scope: str = Query("", description="long (default) | lagging; anything else = long"),
                                      full: int = Query(0, ge=0, le=1, description="1 = every row"),
                                      focus: str = Query("", description="a symbol: its row first, its group open")):
    """🥇 Luk's ⤵️ Undercut subtab (Ajay 2026-12-30): the Hot Sectors names against their daily and weekly levels, with what
    is already stored for today beside them. DISPLAY ONLY, unmeasured. It fetches nothing and writes nothing: the first open
    of a session starts one short child process that reads the saved bars, meanwhile the answer is `warming`. Public read like
    the Luk board. LC.LUK_SECTOR_UC_ON False → the off body, nothing read. A raise → the `unavailable` body, never a 500."""
    from rotation.api import _scrub
    from .luk import constants as LC
    from .luk import sector_undercuts_view as SV
    sc, sym = (x if isinstance(x, str) else "" for x in (scope, focus))    # a direct call passes the Query objects
    every = isinstance(full, int) and full == 1
    qqq = None
    if LC.LUK_SECTOR_UC_ON:
        try:
            qqq = SV.index_now()                                    # memory only, on the loop that owns the book
        except Exception as exc:                                    # noqa: BLE001 - the list without it
            log.warning("chart-maps/sector-undercuts: the QQQ read failed: %s", type(exc).__name__)

    def _run():
        try:
            return _scrub(SV.build_payload(sc, every, sym, qqq=qqq))
        except Exception as exc:                                    # never a 500
            log.warning("chart-maps/sector-undercuts: build failed: %s", type(exc).__name__)
            return _scrub(SV.unavailable(SV.FAULT_TEXT, sc))

    return JSONResponse(await asyncio.to_thread(_run))


@router.post("/chart-maps/luk/scan")
async def chart_maps_luk_scan(email: str = Depends(current_user_email)):
    """🔄 Luk's scan now (Ajay 2026-11-11, verbatim: "Can you put an ondeman scan button for Luk' scans too").
    OWNER-ONLY (auth.is_admin_email — the 🚩 POST's gate; anyone else the stealth 404). Answers at once
    (luk.on_demand.request: started | reused | waiting | closed | refused, Mongo reads only); the pass, when one
    starts, runs in a SUBPROCESS (`python -m chart_maps.luk.run --on-demand`) with its push gate dry. This process
    never runs the pass. Cost: this POST = Mongo reads only; each GET /chart-maps/luk the FE's served poll plan adds
    does its usual ONE live-price fan-out for the shown tiles (≤ ON_DEMAND_WAIT_MAX_SEC / ON_DEMAND_POLL_SEC GETs
    per answer that carries a plan). A direct call (the `Depends` OBJECT as `email`) is a non-owner → 404, never a
    crash."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from .luk import on_demand as LOD
    return JSONResponse(_scrub(await asyncio.to_thread(LOD.request)))


@router.get("/chart-maps/luk/entry-tape")
async def chart_maps_luk_entry_tape(
    id: str = Query("", description="a 🥇 🏁 row id ('{date}|{SYM}|{setup}|aplus')"),
    lite: int = Query(0, ge=0, le=1, description="1 = the row's mini tape (the lite keys)"),
):
    """🕰️ ONE 🥇 A+ row's tape — `luk.tape.entry_tape` over the Luk store (gajjala.tape's payload shape, so the FE's
    GgEntryTape draws it). Every 🥇 A+ rings his phone since 2026-11-01 by his word (LUK_PUSH_MODE live; shadow =
    recorded, never sent); UNMEASURED. NEVER WRITES. 404 for an unknown id; a raising build serves 200 with the fault
    note."""
    from rotation.api import _scrub
    from .gajjala import tape as GTP
    from .luk import tape as LTP

    def _run():
        _id = id if isinstance(id, str) else ""
        lt = isinstance(lite, int) and not isinstance(lite, bool) and lite == 1
        try:
            p = LTP.entry_tape(_id, lite=lt)
        except Exception as exc:                                # never a 500
            log.warning("chart-maps/luk/entry-tape: %s failed: %s", _id[:80], type(exc).__name__)
            p = LTP.fault(_id, lite=lt)
        if p is None:
            return JSONResponse({"detail": GTP.ENTRY_TAPE_WORDS["not_found"]}, status_code=404)
        return JSONResponse(_scrub(p))

    return await asyncio.to_thread(_run)


@router.get("/chart-maps/setup-watch")
async def chart_maps_setup_watch(
    full: int = Query(0, ge=0, le=1, description="1 = every row of every group"),
    email: Optional[str] = Depends(maybe_current_user),
):
    """🔔 The Luk tab's draft list (Ajay via Dot 2026-12-30: "distinct initial forming vs confirmed A+ vs
    expired/triggered earlier"): `chart_maps.setup_watch.view.build` over its own records. OWNER ONLY — anyone else, or
    a direct call with the `Depends` OBJECT, gets {"state": "hidden"} before any store is asked; mode off → the two-key
    off body, likewise. Reads only: no write, no price fetch, no sender. Always 200; a raising build → `unavailable`."""
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    if not is_primary_admin(email if isinstance(email, str) else ""):
        return JSONResponse({"state": "hidden"})
    from rotation.api import _scrub
    from .setup_watch import constants as SWC
    from .setup_watch import view as SWV
    if SWC.mode() == "off":
        return JSONResponse(SWV.off_payload())
    every = isinstance(full, int) and not isinstance(full, bool) and full == 1

    def _run():
        try:
            return _scrub(SWV.build(full=every))
        except Exception as exc:                                    # never a 500
            log.warning("chart-maps/setup-watch: build failed: %s", type(exc).__name__)
            return _scrub(SWV.unavailable())

    return JSONResponse(await asyncio.to_thread(_run))


@router.get("/chart-maps/luk/frames/{symbol}")
async def chart_maps_luk_frames(symbol: str, setup: str = Query(""), tfs: str = Query("")):
    """🥇 One Luk card's other frames (SPEC lukcharts rev 2 §3.3, 2026-12-23; Ajay: "In LUK can you give me a page like
    Gajjalas charts" · "I need base on strategy.. like for short he said it need to be blow 50 day ma"): only the asked
    `tfs` (Daily · 60-min · 1-min), only for a name with a carded 🥇 read this session (`luk.card_frames.build`), built
    off the event loop. NEVER WRITES — completed days are READ from the minute cache, today's minutes and the daily
    bars are fetched and dropped. No owner gate (the board's audience). A non-ticker → 404 with the served sentence;
    every other answer 200 (`no_read` / `error` carry their served reason), never a 500. NaN → null."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from rotation.api import _scrub
    from .luk import card_frames as LCF
    out = await asyncio.to_thread(LCF.build, symbol if isinstance(symbol, str) else "",
                                  setup if isinstance(setup, str) else "",
                                  datetime.now(ZoneInfo("America/New_York")),
                                  tfs=tfs if isinstance(tfs, str) else "")
    if out.get("state") == "bad_symbol":
        return JSONResponse({"detail": LCF.BAD_SYMBOL_TEXT}, status_code=404)
    return JSONResponse(_scrub(out))


# ── 🚫 his broker list (2026-10-17, DECISIONS12 D5, AMENDMENTS12 F1 / F3) ─────────────────────────────────────────────
# Ajay, verbatim: "ok then avoid showing me names that are not eligible in Fidelity then." / "Or just add a tag that not
# eligible on Fidelity". A TAG, never a filter. Each route, in THIS order (R12): the primary-admin gate (a stealth 404
# for anyone else, whatever the body) → the symbol (400 with the served reason) → the write (503 on a store fault) →
# the editor block. The only Mongo write path for the list.
@router.get("/chart-maps/gajjala/broker-flags")
async def chart_maps_gajjala_broker_flags(email: str = Depends(current_user_email)):
    """🚫 The owner's list: {symbols, seed, added, removed, text, broker}. Primary admin only — anyone else 404."""
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it (AMENDMENTS12 F1)
    if not is_primary_admin(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    return await _broker_answer()


@router.post("/chart-maps/gajjala/broker-flags")
async def chart_maps_gajjala_broker_flag_add(request: Request, email: str = Depends(current_user_email)):
    """🚫 Add `{"symbol": "ABCD"}` (out of `removed` when it was there). Primary admin only — anyone else 404 before
    the body is read (AMENDMENTS12 F3: never a 422); a bad / absent JSON body or a non-ticker → 400."""
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it (AMENDMENTS12 F1)
    if not is_primary_admin(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from .gajjala import store as ST
    try:
        payload = await request.json()
    except Exception:                                               # noqa: BLE001 — a bad body is a bad symbol
        payload = None
    sym = ST.broker_symbol(payload.get("symbol") if isinstance(payload, dict) else None)
    return await _broker_write(sym, True, email)


@router.delete("/chart-maps/gajjala/broker-flags/{symbol}")
async def chart_maps_gajjala_broker_flag_remove(symbol: str, email: str = Depends(current_user_email)):
    """🚫 Remove a name (a SEEDED name goes to `removed`); a name not on the list = 200, unchanged. Primary admin only
    — anyone else 404."""
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it (AMENDMENTS12 F1)
    if not is_primary_admin(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from .gajjala import store as ST
    return await _broker_write(ST.broker_symbol(symbol if isinstance(symbol, str) else None), False, email)


async def _broker_answer():
    """The editor block, read off the event loop (GT.editor_block over the default store)."""
    from rotation.api import _scrub
    from .gajjala import store as ST
    from .gajjala import tab as GT
    return JSONResponse(_scrub(await asyncio.to_thread(lambda: GT.editor_block(ST.default()))))


async def _broker_write(sym, on: bool, email):
    """400 (not a ticker) → the write (503 when nothing could be saved) → the editor block. Called only past the gate."""
    from .gajjala import store as ST
    from .gajjala import tab as GT
    if sym is None:
        return JSONResponse({"detail": GT.BROKER_BAD_SYMBOL}, status_code=400)
    res = await asyncio.to_thread(lambda: ST.default().set_broker_flag(sym, on, by=email))
    if res is None:
        return JSONResponse({"detail": GT.BROKER_WRITE_FAULT}, status_code=503)
    return await _broker_answer()


@router.get("/chart-maps/news")
async def chart_maps_news():
    """📰 News tab (Ajay 2026-09-24). Four served reads, one payload. The market word is the
    Market Gauge's own state mapped once in news_tab.MARKET_WORD — nothing invented. The macro
    rows are the calendar at its ONE cache key (macro_calendar.DEFAULT_DAYS): this route takes
    NO window parameter so it can never evict the gauge's 14-day doc or reach the padding
    defect at 21+ days. Gates nothing, pushes nothing, ranks nothing."""
    from rotation.api import _scrub
    from . import news_tab
    return JSONResponse(_scrub(await news_tab.build()))


@router.get("/chart-maps/high-adr")
async def chart_maps_high_adr(etfs: int = Query(0, ge=0, le=1)):
    """📏 High ADR (Ajay 2026-12-07: "Can you create me a tab with high ADR next to Gajjala and gajjala watch.." ·
    "Sort by highest ADR" · "Ignore the board cards"). ONE table read off the latest SEPA scan (high_adr_tab.served —
    the shared scan dict, read-only; memoised per scan write): rows with adr_pct ≥ sepa.adr.ADR_LEADER_MIN, ADR desc.
    `etfs=1` keeps the ETF rows (hidden and counted by default). No fetch, no write. Display only — UNMEASURED."""
    from rotation.api import _scrub
    from . import high_adr_tab
    return JSONResponse(_scrub(await asyncio.to_thread(high_adr_tab.served, bool(etfs))))


@router.get("/chart-maps/oversold")
async def chart_maps_oversold(etfs: int = Query(0, ge=0, le=1), email: Optional[str] = Depends(maybe_current_user)):
    """🪫 Oversold (Ajay 2026-12-09: "Just display only and also add SOXL in to that list" · "Whole scan universe").
    ONE table off a memoised background build (oversold_tab.served): Wilder RSI-14 < 30 or Connors RSI-2 < 10 above the
    200-day, on cached closed bars only — no fetch, no write. `etfs=1` keeps the ETF rows (hidden and counted by
    default). Long Term marks only for the owner + the Long Term tab's shared viewers (a direct call with the Depends
    OBJECT is served as public). Display only — UNMEASURED as rules. 🩳 2026-12-09: each row carries the house
    short-interest cell (`si`) and the payload an `si_view` (Oversold + SI at or above SI_HIGH_PCT of float) — one
    chunked Mongo read per build, never a fetch. 2026-12-30: a ready payload also carries `rvol` beside the rows
    (rvol_obs.serve.attach: relative volume of the last completed session for the rows THIS viewer gets, from stored
    bars); oversold_tab.served itself is unchanged."""
    from rotation.api import _scrub
    from long_term_list import api as LTA
    from rvol_obs import serve as RV
    from . import oversold_tab
    e = email if isinstance(email, str) else ""
    lt = bool(LTA._is_owner(e) or LTA._is_shared_viewer(e))
    flag = bool(etfs) if isinstance(etfs, int) and not isinstance(etfs, bool) else False
    return JSONResponse(_scrub(await asyncio.to_thread(
        lambda: RV.attach("oversold", oversold_tab.served(include_etfs=flag, include_long_term=lt)))))


@router.get("/chart-maps/bnf-dip")
async def chart_maps_bnf_dip(email: Optional[str] = Depends(maybe_current_user)):
    """🇯🇵 BNF 25-day dip (Ajay 2026-12-10: "Creat a new tab for BNF's strategy"). 🔴 Outside Gajjala. ONE table off a
    memoised background build (bnf_dip_tab.served) on cached closed bars only — no fetch, no write. Display only: LEAD,
    not proven; never pushes, never gates. 🔄 2026-12-10: a house owner (auth.is_admin_email) also gets the `scan`
    block (bnf_dip_scan.block — the button's label, state and words); anyone else, and a direct call with the Depends
    OBJECT, gets bnf_dip_tab.served byte for byte. 2026-12-30: a ready payload also carries `rvol` beside the rows
    (rvol_obs.serve.attach: relative volume of the last completed session, stored bars only); bnf_dip_tab.served itself
    is unchanged."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    from rotation.api import _scrub
    from rvol_obs import serve as RV
    from . import bnf_dip_scan
    owner = bool(is_admin_email(email if isinstance(email, str) else ""))
    return JSONResponse(_scrub(await asyncio.to_thread(lambda: RV.attach("bnf_dip", bnf_dip_scan.served(owner=owner)))))


@router.post("/chart-maps/bnf-dip/scan")
async def chart_maps_bnf_dip_scan(email: str = Depends(current_user_email)):
    """🔄 Scan now on 🇯🇵 BNF (Ajay 2026-12-10, verbatim: "Can you give me a scan button on BNF page please").
    OWNER-ONLY — a house owner (auth.is_admin_email, the 🚩 scan-now gate); anyone else gets the stealth 404. Answers at
    once (bnf_dip_scan.request: started | waiting | reused | refused); a build, when one starts, is the tab's own ONE
    background build of its current memo key (cached closed bars only — no fetch, no write, no alert, no order). A
    direct call (the `Depends` OBJECT as `email`) is a non-owner → 404, never a crash."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import bnf_dip_scan
    return JSONResponse(_scrub(await asyncio.to_thread(bnf_dip_scan.request)))


@router.get("/chart-maps/filings")
async def chart_maps_filings(end: Optional[str] = Query(None, max_length=10)):
    """📑 Filings (Ajay 2026-12-16: "track all the filings by this channels notification ... track their progress").
    🔴 Outside Gajjala — a FACT TABLE of StockTwits @FilingTracker posts, the price since each post and the 🔥 Hottest
    attributes (filing_tracker.board.served). Mongo reads + ONE snapshot for the live rows; kick-on-read refresh in a
    daemon worker. Never pushes, never gates. `end` = YYYY-MM-DD of an older page (a bad one = the latest page); a
    direct call hands the Query OBJECT, read as None."""
    from rotation.api import _scrub
    from filing_tracker import board
    e = end if isinstance(end, str) else None
    return JSONResponse(_scrub(await asyncio.to_thread(lambda: board.served(end=e))))


def _news_fud_reader(email) -> bool:
    """🧾 Who may read the FUD check reports — news_fud.READERS. "owner" = the primary owner only (ollama_chat.api
    .is_primary_admin of the forwarded X-User-Email; a direct call with the Depends OBJECT is a non-owner); "tab" =
    every signed-in user with the 📰 News tab. Any other value fails CLOSED (owner only). Built "owner": the reports
    quote his asks and print host paths (HIS CALL, spec §7.1)."""
    from . import news_fud
    if news_fud.READERS == news_fud.READERS_TAB:                     # ONLY this exact value opens it; anything else = owner
        return True
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    return bool(is_primary_admin(email if isinstance(email, str) else ""))


@router.get("/chart-maps/news/fud")
async def chart_maps_news_fud_list(email: str = Depends(current_user_email)):
    """🧾 FUD check reports (Ajay 2026-12-04) — the stored runs, newest first (news_fud.list_payload). Read-only, the
    primary owner's by default (news_fud.READERS; anyone else the stealth 404 before any store call). Gates nothing,
    pushes nothing. NO write route exists — a report is loaded only by `python -m chart_maps.news_fud ingest`."""
    if not _news_fud_reader(email):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import news_fud
    return JSONResponse(_scrub(await asyncio.to_thread(news_fud.list_payload)))


@router.get("/chart-maps/news/fud/{run_id}")
async def chart_maps_news_fud_report(run_id: str, email: str = Depends(current_user_email)):
    """🧾 FUD check reports (Ajay 2026-12-04) — ONE stored run as it was written (news_fud.report_response: 200 /
    404 not found / 503 store down). Read-only, the primary owner's by default (news_fud.READERS; anyone else the
    stealth 404 before any store call). Gates nothing, pushes nothing. NO write route exists."""
    if not _news_fud_reader(email):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import news_fud
    status, body = await asyncio.to_thread(news_fud.report_response, run_id)
    return JSONResponse(_scrub(body), status_code=status)


def _news_overnight_reader(email) -> bool:
    """🌙 Who may read the overnight news view — news_overnight_core.READERS (mirrors _news_fud_reader). "owner" = the
    primary owner only (ollama_chat.api.is_primary_admin of the forwarded X-User-Email; a direct call with the Depends
    OBJECT is a non-owner); "tab" = every signed-in user with the 📰 News tab. Any other value fails CLOSED (owner
    only). Built "owner" (HIS CALL H15)."""
    from . import news_overnight_core as NOC
    if NOC.READERS == NOC.READERS_TAB:                               # ONLY this exact value opens it; anything else = owner
        return True
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    return bool(is_primary_admin(email if isinstance(email, str) else ""))


@router.get("/chart-maps/news/overnight")
async def chart_maps_news_overnight(session: Optional[str] = Query(None),
                                    email: str = Depends(current_user_email)):
    """🌙 Overnight news (Ajay 2026-12-20, Lopez-Lira & Tang labels) — one session's stored YES / NO / UNKNOWN labels
    per single-ticker headline, the app's score per ticker, and Massive's final gap / open→close once settled
    (news_overnight.served: Mongo reads only, at most one background kick). Read-only, the primary owner's by default
    (news_overnight_core.READERS; anyone else the stealth 404 before any store call). `session` carries NO query
    validator — a 422 would answer before the gate and tell a non-owner the route exists; news_overnight_core
    .parse_session reads it (a bad one = the current session). UNMEASURED; gates nothing, pushes nothing."""
    if not _news_overnight_reader(email):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import news_overnight
    s = session if isinstance(session, str) else None
    return JSONResponse(_scrub(await asyncio.to_thread(lambda: news_overnight.served(session=s))))


@router.get("/chart-maps/news/overnight/chips")
async def chart_maps_news_overnight_chips(email: str = Depends(current_user_email)):
    """📰 Overnight-news chips (Ajay 2026-12-20) — the current session's per-symbol chip map for the SEPA cards
    (news_overnight_chip.chip_map: ONE labels read + the view's own aggregate; no kick). The view's readers only
    (news_overnight_core.READERS; anyone else the stealth 404 before any store call). UNMEASURED; gates nothing."""
    if not _news_overnight_reader(email):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import news_overnight_chip as NOCH
    return JSONResponse(_scrub(await asyncio.to_thread(NOCH.chip_map)))


@router.get("/chart-maps/news/overnight/track")
async def chart_maps_news_overnight_track(email: str = Depends(current_user_email)):
    """🧾 Overnight-news track record (Ajay 2026-12-20) — the label's actual win rate per settled session beside that
    day's base (news_overnight_track.served: Mongo reads only, no settle, no score). The view's readers only (the
    stealth 404 before any store call). Display only."""
    if not _news_overnight_reader(email):
        raise HTTPException(status_code=404, detail="Not Found")
    from rotation.api import _scrub
    from . import news_overnight_track as NOT_
    return JSONResponse(_scrub(await asyncio.to_thread(NOT_.served)))


@router.get("/chart-maps/ipo/upcoming/{symbol}")
async def chart_maps_ipo_upcoming(symbol: str):
    """🗓️ "Coming up" drill-in — the fact sheet for ONE expected listing.

    Ajay 2026-09-20: *"Can you gather similar info about these please like the
    ticket and make them clicable the onesin IPO tab that are future"*.

    Fetched on a CLICK and nowhere else: `board()` never calls this, because a
    cold open costs three to four rate-paced EDGAR GETs and a multi-megabyte
    download, which is not something a board load may pay per row.

    Nothing here is measured, nothing here is an LLM summary, and no number
    ever leaves the registration filing — the revenue and net-loss lines are
    sentences the prospectus printed, with their own units and period headers
    beside them.

    503 — Finnhub's calendar could not be read, so the symbol cannot be looked
    up at all. 404 — the calendar was read and this symbol is not an expected
    listing inside the forward window; a deal Finnhub flips to `priced` leaves
    the strip and answers 404 here.
    """
    from . import ipo as IPO
    from . import ipo_upcoming as IU

    sym = (symbol if isinstance(symbol, str) else "").strip().upper()
    row, cal_ok, reason = await asyncio.to_thread(IU.calendar_row, sym)
    if row is None:
        if not cal_ok:
            return JSONResponse(
                status_code=503,
                content={"detail": f"Finnhub's IPO calendar could not be read "
                                   f"({reason}), so {sym} cannot be looked up "
                                   f"right now."})
        return JSONResponse(
            status_code=404,
            content={"detail": f"{sym} is not an expected listing in the next "
                               f"{IPO.FORWARD_DAYS} days on Finnhub's IPO "
                               f"calendar."})
    return JSONResponse(await IU.lookup(sym, row))


@router.get("/chart-maps/card-charts")
async def chart_maps_card_charts(symbols: str = Query(""), live: Optional[str] = Query(None)):
    """📈 The SEPA card charts (Ajay 2026-12-18: "Can you just put the charts on
    this please from 1 year like duam momentum tab"): one year of daily candles
    per asked symbol, drawn like the 🏎️ Dual Momentum tile, composed in
    chart_maps/card_charts.py from ONE cached-frames find (never a fetch, never
    a write), one snapshot call, the DM tile's zone bands and the 🔑 key levels.

    422 — no usable ticker. 413 — over the board's tile cap, refused whole
    (never a partial cut). 503 — the price cache is unreachable, so the card
    retries instead of saying "no price history".

    ⤢ 2026-12-29: exactly `?live=0` → stored closed sessions only, no snapshot
    call, and `"live": false` in the answer; any other value is the answer above,
    unchanged (a STRING on purpose: never a 422)."""
    from rotation.api import _scrub
    from . import card_charts as CC
    raw = symbols if isinstance(symbols, str) else ""            # a direct call passes the Query object
    syms = CC.parse(raw)
    if not syms:
        return JSONResponse({"detail": CC.BAD_QUERY_TEXT}, status_code=422)
    if len(syms) > CC.cap():
        return JSONResponse({"detail": CC.too_many_text(len(syms), CC.cap())}, status_code=413)
    try:
        out = await (asyncio.to_thread(CC.compose, syms, live=False) if live == "0"
                     else asyncio.to_thread(CC.compose, syms))
    except CC.StoreDown:
        return JSONResponse({"detail": CC.STORE_DOWN_TEXT}, status_code=503)
    from sepa import daily_range as DR                      # 2026-12-30: ATR9 / ADR9, numbers only; never raises
    await asyncio.to_thread(DR.attach_tiles, out.get("tiles"))
    return JSONResponse(_scrub(out))


# ── LUK-MODIFIED (2026-12-31): a research tab, owner only. Nothing here sends, orders, gates or runs on a schedule. ──────────
def _luk_modified_owner(email: str = Depends(current_user_email)):
    """The market-wide intraday routes' gate (patterns/api.py `_intraday_admin`): 403 for anyone else."""
    from auth import is_admin_email                                  # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=403, detail="admin only")


async def _luk_modified(fn, *args):
    """One answer off the event loop, NaN → null. 409 a scan already runs, 503 the store is down."""
    from rotation.api import _scrub
    from .luk_modified.scan import Busy
    from .luk_modified.store import StoreDown
    try:
        return JSONResponse(_scrub(await asyncio.to_thread(fn, *args)))
    except Busy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except StoreDown as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


def _luk_modified_variant(variant: Optional[str]) -> Optional[str]:
    from .luk_modified.states import VARIANTS
    if variant and variant not in VARIANTS:
        raise HTTPException(status_code=400, detail="no such variant")
    return variant or None


def _luk_modified_symbol(symbol: str) -> str:
    from .luk_modified.intraday import SYMBOL
    sym = symbol.strip().upper()
    if not SYMBOL.fullmatch(sym):
        raise HTTPException(status_code=400, detail="not a valid symbol")
    return sym


@router.get("/chart-maps/luk-modified", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified(variant: Optional[str] = None):
    """The last scan's names under one variant (ND | S | W | N | D). Reads our own collections; starts nothing."""
    from .luk_modified import scan as LMS
    return await _luk_modified(LMS.results, _luk_modified_variant(variant))


@router.post("/chart-maps/luk-modified/scan", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_scan():
    """Starts one scan of the saved daily bars in its own process. 409 while one runs."""
    from .luk_modified import scan as LMS
    return await _luk_modified(LMS.start)


@router.get("/chart-maps/luk-modified/chart/{symbol}", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_chart(symbol: str, variant: Optional[str] = None):
    """One year of saved completed daily bars with the 9 / 21 / 50 EMAs and the merge / turn / invalidated dates."""
    from .luk_modified import charts as LMC
    return await _luk_modified(LMC.chart, _luk_modified_symbol(symbol), _luk_modified_variant(variant))


@router.get("/chart-maps/luk-modified/events", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_events(limit: int = Query(100, ge=1, le=500)):
    """The shadow log: fresh states as the scans wrote them, newest first. Nothing was sent for any of them."""
    from .luk_modified import scan as LMS
    return await _luk_modified(LMS.events, limit)


@router.get("/chart-maps/luk-modified/study", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_study():
    """The study's own files, once they are copied into the package; each case says whether its chart can be drawn."""
    from .luk_modified import charts as LMC
    return await _luk_modified(LMC.study)


@router.get("/chart-maps/luk-modified/study/chart/{symbol}", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_study_chart(symbol: str, signal_date: str = "", variant: Optional[str] = None):
    """A study case's chart, cut at its signal date, with the next 20 bars apart under `after`."""
    from datetime import date as _date
    from .luk_modified import charts as LMC
    try:
        day = _date.fromisoformat(signal_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="signal_date must be YYYY-MM-DD") from None
    return await _luk_modified(LMC.study_chart, _luk_modified_symbol(symbol), day, _luk_modified_variant(variant))


@router.post("/chart-maps/luk-modified/intraday", dependencies=[Depends(_luk_modified_owner)])
async def chart_maps_luk_modified_intraday(payload: Any = Body(default=None)):
    """The owner's check of at most 20 names on completed 1-minute and 5-minute bars, through the market-wide intraday scan's
    loader. Manual only; its thresholds are not validated."""
    from .luk_modified import intraday as LMI
    try:
        symbols = LMI.symbols_of(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return await _luk_modified(LMI.check, symbols)
