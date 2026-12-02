"""📊 Gajjala's Watch — recompute ONE name's volume profile on demand (2026-12-01, spec vpbtn rev 2 §3.2, WP be).

Ajay, verbatim (2026-12-01): "The new build you are doing can you make it on demand to re calculate for newly added
Stock from Zeonddo live.. So I can refresh it if the volume profile is stale like the rules button give me a volume
profile button. at the bottom"

The ▶ Rules on-demand pattern (run_rules.run) for ONE name, minus the closed gate and the memo. It rings nothing,
changes no rule, and writes ONLY the three 📊 keys (VP.TILE_KEY, VP.AT_KEY, VP.TO_KEY) of an EXISTING tile doc, never
over a newer loop write (`store_filter`: `loaded_at` not after this tap's stamp; upsert False). A name with no chart yet
starts the ➕ build child (the `build` callable api.py injects — `_request_build`, single-flight) and fetches nothing.
The bars are the minute loop's own (`build.frames` with `run_rules.load_day`), the block the loop's own
(`vprofile.tile_block`) — no formula here. ONE refresh at a time in this process, any name (C3). A prior-day read
failure never replaces a full stored profile with a today-only one (C2).

Display only, 🔴 outside Gajjala's playbook, UNMEASURED.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from chart_maps.gajjala import run as RUN
from . import build as BLD, colls as CO, constants as C, payload as PL, run_rules as RR, store as WST
from . import vprofile as VP

log = logging.getLogger("chart_maps.gajjala_watch.vp_refresh")

STATES = ("ok", "bad_symbol", "off", "error", "not_listed", "busy", "no_prints", "no_bars", "failed", "building")
ANSWER_KEYS = C.VP_REFRESH_ANSWER_KEYS
BUILD_OK = ("spawned", "running")          # api._request_build's answers that mean a child is (now) building
_RUN = threading.Lock()                    # [C3] ONE refresh at a time in this process, any name

# ── words (served; all MINE — HIS CALL 8) ──────────────────────────────────────────────────────────────────────────
OK_TEXT = "📊 Recomputed {at} ET"
OK_NEWER_TEXT = "📊 The board already has a newer profile for {sym}."
OK_NOT_SAVED_TEXT = "📊 Recomputed {at} ET — shown on this screen only (not saved)."
BUSY_TEXT = "📊 Another volume profile is recomputing — tap again in a moment."
NOT_LISTED_TEXT = "{sym} is not on your Watch — add it first."
BUILDING_TEXT = "📊 {sym} has no chart yet — building it now; the profile comes with it."
NO_PRINTS_TEXT = "No prints yet today for {sym} — the profile was left as it was."
NO_BARS_TEXT = "No minute bars for {sym} today or the session before — the profile was left as it was."
FAILED_TEXT = "The minute bars could not be read just now — the profile was left as it was. Tap 📊 again."
OFF_TEXT = "Recomputing the volume profile from the Watch is switched off."
ERROR_TEXT = "The volume profile could not be recomputed: {why}"


def answer(state, sym, **body) -> dict:
    """EXACTLY ANSWER_KEYS; `text` always a str; `stored` False and `vprofile` None unless given."""
    out = {k: None for k in ANSWER_KEYS}
    out.update(state=state, symbol=sym, text="", stored=False, vprofile=None)
    for k, v in body.items():
        if k in out:
            out[k] = v
    if not isinstance(out["text"], str):
        out["text"] = ""
    out["stored"] = out["stored"] is True
    return out


def store_filter(sym, at) -> dict:
    """[C4b] The name's EXISTING doc whose `loaded_at` is not after this tap's stamp (absent or ≤ at)."""
    return {"_id": sym, "loaded_at": {"$not": {"$gt": at}}}


def store_block(tiles, sym, block, at) -> bool:
    """$set ONLY the three 📊 keys, upsert False → True when a doc matched. Raises → the caller logs ONE line."""
    res = tiles.update_one(store_filter(sym, at),
                           {"$set": {VP.TILE_KEY: block, VP.AT_KEY: at, VP.TO_KEY: block["to_et"]}}, upsert=False)
    return bool(getattr(res, "matched_count", 0))


def _read(sym, now, *, db, load, build) -> dict:
    session = BLD.session_of(now)[0]
    cs = CO.colls(db)
    if cs is None:
        return answer("error", sym, text=ERROR_TEXT.format(why=RR.LIST_ERROR_WHY))
    tiles = cs["tiles"]
    doc = tiles.find_one({"_id": sym}, {"loaded_at": 1, VP.TILE_KEY: 1})
    if not isinstance(doc, dict) or doc.get("loaded_at") is None:           # [C7] no chart yet → the ➕ build child
        b = build() if build else "error"
        if b in BUILD_OK:
            return answer("building", sym, text=BUILDING_TEXT.format(sym=sym))
        return answer("failed", sym, text=FAILED_TEXT)
    pn: dict = {}
    F = BLD.frames([sym], session, now, load_day=load or RR.load_day, budget_sec=C.RUN_BUDGET_SEC, stats={},
                   per_name=pn)
    status = BLD.status_of(pn.get(sym, {}))
    fr = F.get(sym)
    if fr is None or status != "loaded":
        if status == "no_prints":
            return answer("no_prints", sym, text=NO_PRINTS_TEXT.format(sym=sym))
        if status == "no_bars":
            return answer("no_bars", sym, text=NO_BARS_TEXT.format(sym=sym))
        return answer("failed", sym, text=FAILED_TEXT)
    block = VP.tile_block(fr, session, now)
    if block is None:
        return answer("failed", sym, text=FAILED_TEXT)
    if block["prev_missing"]:                                               # [C2] never a full profile → today-only
        old = VP.served(doc, as_of=None, stale=False)
        if isinstance(old, dict) and old["prev_missing"] is False and old["prev_session"] == block["prev_session"]:
            return answer("failed", sym, text=FAILED_TEXT)
    at = RUN._utc(now)
    try:
        wrote = "stored" if store_block(tiles, sym, block, at) else "newer"
    except Exception as exc:                                                # noqa: BLE001
        log.warning("gajjala_watch vp refresh: write failed: %s", type(exc).__name__)
        wrote = "error"
    at_et = PL._clock(at, now)
    text = {"stored": OK_TEXT.format(at=at_et), "newer": OK_NEWER_TEXT.format(sym=sym)}.get(
        wrote, OK_NOT_SAVED_TEXT.format(at=at_et))
    return answer("ok", sym, text=text, at_et=at_et, stored=(wrote == "stored"),
                  vprofile=VP.served({VP.TILE_KEY: block}, as_of=at_et, stale=False))


def refresh(symbol, now=None, *, db=None, load: Optional[Callable] = None,
            build: Optional[Callable[[], str]] = None) -> dict:
    """The ONE answer (EXACTLY ANSWER_KEYS). Never raises. Order: bad symbol → off → the Watch list → not listed →
    the process lock (busy at once) → one read."""
    sym = None
    try:
        now = PL._now(now)
        sym0 = WST.normalize(symbol)
        if sym0 is None:
            return answer("bad_symbol", None, text=PL.store_text("bad_symbol", None))
        sym = sym0
        if not C.VP_REFRESH_ON or not VP.VPROFILE_ON:
            return answer("off", sym0, text=OFF_TEXT)
        try:
            names = RR.watch_names(db, now)
        except Exception as exc:                                            # noqa: BLE001
            log.warning("gajjala_watch vp refresh: watch list unreadable: %s", type(exc).__name__)
            return answer("error", sym0, text=ERROR_TEXT.format(why=RR.LIST_ERROR_WHY))
        listed = RR.listed_as(sym0, names)
        if listed is None:
            return answer("not_listed", sym0, text=NOT_LISTED_TEXT.format(sym=sym0))
        sym = listed
        if not _RUN.acquire(blocking=False):
            return answer("busy", sym, text=BUSY_TEXT)
        try:
            return _read(sym, now, db=db, load=load, build=build)
        finally:
            _RUN.release()
    except Exception as exc:                                                # noqa: BLE001
        log.warning("gajjala_watch vp refresh failed: %s", type(exc).__name__)
        return answer("error", sym, text=ERROR_TEXT.format(why=type(exc).__name__))


__all__ = ["refresh", "answer", "store_filter", "store_block", "STATES", "ANSWER_KEYS"]
