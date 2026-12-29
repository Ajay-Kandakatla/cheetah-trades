"""📈 1-year charts on the SEPA cards — GET /chart-maps/card-charts (2026-12-18).

Ajay 2026-12-18: "Can you just put the charts on this please from 1 year like
duam momentum tab". Each /sepa card asks for its own symbol(s) when it scrolls
into range and draws the answer with the 🏎️ Dual Momentum tile's chart engine.

COMPOSED FROM THE BOARD'S OWN HELPERS, in the DM builder's order (minus the 🎯
read): one cached-frames find, one snapshot call, the board's bar attach fed
from that find, the DM tile's zone bands (`board.dm_zone_bands`) and the 🔑 key
levels. Nothing here is a parallel engine.

READ-ONLY BY CONSTRUCTION. The ONLY bar source of a request is the ONE
`_burst_frames` find (`prices.bulk_cached_frames`: never a fetch, no TTL). The
frames are handed to the board bar attach as `frames=`, so a cached doc older than the
price cache's TTL is drawn as cached — this GET never asks the provider for
prices and never writes the price cache (spec rev 2, critique C1). A symbol
the find does not hold is `missing` (the only "no price history" answer); a
symbol it holds that still comes back with no bars is `failed` (an engine
fault — the card retries, it never says "no price history").

DISPLAY ONLY: nothing here gates, sorts, pushes, sizes or enters.
"""
from __future__ import annotations

import logging

log = logging.getLogger("chart_maps.card_charts")

PATH = "/chart-maps/card-charts"
TILE_KEYS = ("symbol", "bars", "bands", "lines", "curves", "markers", "vol_avg", "ema_overlay")
BAD_QUERY_TEXT = "symbols must be a comma-separated list of tickers"
STORE_DOWN_TEXT = "price cache unavailable — charts cannot be read right now"


class StoreDown(RuntimeError):
    """The price cache could not be reached at all (503, never "no history")."""


def bars() -> int:
    """One trading year — the DM tile's window, read by name."""
    from . import board as B
    return int(B.ZONE_BARS_MAX)


def cap() -> int:
    """The per-read symbol cap — the board's own tile cap, read by name."""
    from . import board as B
    return int(B.LIMIT_MAX)


def too_many_text(n: int, cap_: int) -> str:
    """The 413 detail."""
    return f"up to {int(cap_)} symbols per chart read — {int(n)} sent"


def parse(symbols) -> list[str]:
    """`?symbols=A,B,C` -> ["A", "B", "C"]: str only, split on ",", then the
    live card's normalize (strip, upper, empties dropped, de-duplicated in order)."""
    from . import live_card as LC
    if not isinstance(symbols, str):
        return []
    return LC.normalize(symbols.split(","))


def store_up() -> bool:
    """True when the price cache answers; any exception is False."""
    try:
        from sepa import prices
        return prices._get_mongo() is not None
    except Exception:                                           # noqa: BLE001
        return False


def _skeleton(sym: str) -> dict:
    return {"symbol": sym, "bars": [], "bands": [], "lines": [], "markers": [],
            "badges": [], "stats": []}


def _zone_bands(tiles: list, known: list, live: dict) -> None:
    """The DM tile's demand band + first lid on every tile with bars, in place.
    One zone-store read; a store fault or a name with no doc draws no band."""
    from . import board as B
    from . import dual_momentum_tab as DMT
    try:
        from supply_demand import zone_store
        _day, docs = zone_store.load_latest(known)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("card-charts: zone store read failed: %s", exc)
        docs = {}
    docs = docs if isinstance(docs, dict) else {}
    for t in tiles:
        if not t.get("bars"):
            continue
        sym = t["symbol"]
        try:
            doc = docs.get(sym) or {}
            snap = (live or {}).get(sym) or {}
            px = B._snapshot_print(snap)
            if px is None:
                px = B._f(t["bars"][-1].get("c"))
            prev = B._f(snap.get("prev_day_close"))
            if prev is None:
                prev = B._f(doc.get("prev_close"))
            zone = DMT.zone_read(px, doc, None, prev_close=prev)
            t["bands"].extend(B.dm_zone_bands(zone))
        except Exception as exc:                                # noqa: BLE001
            log.debug("card-charts: zone bands %s failed: %s", sym, exc)


def compose(symbols: list[str]) -> dict:
    """{bars, tiles, missing, failed} for the asked symbols. Raises StoreDown
    when the find came back empty AND the price cache is unreachable."""
    from . import board as B
    from . import live_card as LC

    syms = LC.normalize(symbols)
    frames = B._burst_frames(syms)                              # ONE find — the only bar source
    frames = frames if isinstance(frames, dict) else {}
    if not frames and not store_up():
        raise StoreDown(STORE_DOWN_TEXT)
    known = [s for s in syms if s in frames]
    missing = [s for s in syms if s not in frames]

    tiles = [_skeleton(s) for s in known]
    raw = B._bulk_snaps(known) if known else {}                 # ONE snapshot call
    raw = raw if isinstance(raw, dict) else {}
    if tiles:
        B._attach_bars(tiles, bars(), snaps=raw, frames=frames)
    live = B._live_from_snaps(tiles, raw) if tiles else {}
    live = live if isinstance(live, dict) else {}

    drawn = [t for t in tiles if t.get("bars")]
    _zone_bands(drawn, known, live)
    if drawn:
        try:
            B.attach_key_levels(drawn, {}, live=live, frames=frames)
        except Exception as exc:                                # noqa: BLE001
            log.debug("card-charts: key levels unavailable: %s", exc)

    served = {}
    failed = []
    for t in tiles:
        if t.get("bars"):
            served[t["symbol"]] = {k: t[k] for k in TILE_KEYS if k in t}
        else:
            failed.append(t["symbol"])
    return {"bars": bars(), "tiles": served, "missing": missing, "failed": failed}
