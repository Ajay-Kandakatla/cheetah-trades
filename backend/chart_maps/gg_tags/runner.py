"""🏷 GG premarket tag — the cron child (spec tapetap §3.3, package be-pass, 2026-12-10). INFO ONLY: nothing here is a
filter, sort, gate, push, alert, lane or Auto-Pilot input; it writes its own two collections and nothing else.

Spawned DETACHED at the END of the 🚩 cron pass (`python -m chart_maps.gg_tags.runner --child`, C.ARGV_CHILD — the
run_1m rule, never in-process). One pass:
  1. switch off → "off"; outside run.in_window → "closed"; session = tab.session_for(now).
  2. the GG5 lease over C.COLL_STATE with ST.LEASE_ON_DEMAND — the FREE-ONLY claim (no 240 s cron gap);
     held → note_busy + "busy". Released with the claim's token in `finally`.
  3. names: his 👀 Watch names (run_rules.watch_names order) → the 🚩 carded names not already listed, by
     (tab.TILE_STATES index of the best carded state, symbol) → the 🩳-listed read names A–Z → the past-A+ names with a
     read that session A–Z (2026-12-13, spec ptag §3.2); cut at C.MAX_NAMES; store.ensure for each.
  4. 🅿️ step, NO fetch: the stored pass pm_levels, else the Watch tile's stored 1-minute bars, over the float the card
     shows (gajjala_watch.float_read.section) → pm.block → store.set_pm.
Then store.write_pass (PASS_KEYS) on every claimed run. The child NEVER pulls tape: the tape tags are read on tap for one
name (on_tap.py) — his pick 2026-12-10 "🅿️ now, tape on tap", after the measured refusals (docs/gajjala/tape_tags).
`--dry-run`: the package's two collections in memory (store.DryDB), every other read real and read-only; writes NOTHING.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import store as ST

from . import constants as C
from . import store

log = logging.getLogger("chart_maps.gg_tags.runner")
ET = ZoneInfo("America/New_York")

PROC_NAME = "gg tape tags"
PM_KEYS = ("tagged", "no_float", "float_suspect", "no_volume")
PASS_KEYS = ("_id", "at", "session", "state", "names", "capped", "pm", "wall_s", "max_rss_mb")


# ── dependencies (real by default; tests and --dry-run swap them) ─────────────────────────────────────────────────────
def _watch_names(db, now):
    from chart_maps.gajjala_watch import run_rules
    return run_rules.watch_names(db, now)


def _tags(names, session, is_today):
    from chart_maps.gajjala_watch import tags as WT
    return WT.section(names, session, is_today)


def _floats(names, session, now, tags_by):
    from chart_maps.gajjala_watch import float_read as FR
    return FR.section(names, session, now, tags_by)


def _pass_doc(st):
    return st.latest_cron_pass()


def _pm():
    from . import pm
    return pm


def _aplus_names(session) -> set:
    """{SYM} with a 🚩 A+ ring in runseat.keep_window(session) — the SAME two calls the 🅰️ page's members make:
    RS.aplus_rings(RS.keep_window(session), stores=RT._default_stores()). Imported at call time. RAISES.
    Ajay 2026-12-13: "Add P tag to SI and Past A+ too.." (spec ptag rev 2 §3.2)."""
    from chart_maps.gajjala_watch import runseat as RS
    from chart_maps.gajjala_watch import runtrack as RT
    rings = RS.aplus_rings(RS.keep_window(session), stores=RT._default_stores())
    return {h for h in (_house(r.get("symbol")) for r in rings or [] if isinstance(r, dict)) if h}


@dataclass
class Deps:
    clock: Callable = time.monotonic
    carded: Callable = store.carded_today     # (st, session) → [read doc]
    watch_names: Callable = _watch_names      # (db, now) → [SYM]
    tags: Callable = _tags                    # (names, session, is_today) → {SYM: tags block}
    floats: Callable = _floats                # (names, session, now, tags_by) → {SYM: float block}
    pass_doc: Callable = _pass_doc            # (st) → the 🚩 latest cron pass doc | None
    tiles: Callable = store.tiles_for         # (db, names) → {SYM: tile doc}
    pm: object = None                         # None → chart_maps.gg_tags.pm (tests fake it here)
    listed: Callable = store.listed_today     # (st, session) → [{"symbol", "hsi"}] — 2026-12-13 🩳 + 🅰️ names
    aplus: Callable = _aplus_names            # (session) → {SYM} with a 🚩 A+ ring in the 📅 window — 2026-12-13


def _default_deps() -> Deps:
    return Deps()


def _real_db():
    from portfolio.store import _get_db
    return _get_db()


def _store():
    return ST.default()


# ── switch / spawn ───────────────────────────────────────────────────────────────────────────────────────────────
def enabled() -> bool:
    """On unless C.ENV_SWITCH says "off" (tests/conftest.py assigns "off" for the whole test session)."""
    return os.environ.get(C.ENV_SWITCH, "on").strip().lower() != "off"


def spawn() -> bool:
    """Start the child DETACHED (run_1m._popen). True when started; never raises."""
    try:
        from chart_maps.gajjala import run_1m
        return run_1m._popen(list(C.ARGV_CHILD), PROC_NAME) is not None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: spawn raised %s", type(exc).__name__)
        return False


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _utc(now) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _house(s) -> str:
    from chart_maps.gajjala_watch import colls as CO
    return CO.house(s) if isinstance(s, str) else ""


def _fold(s) -> str:
    from chart_maps.gajjala_watch import colls as CO
    return CO.fold(s)


def _r(v, n=3) -> float:
    v = float(v or 0.0)
    return round(v, n) if math.isfinite(v) else 0.0


def _max_rss_mb() -> float:
    try:
        import resource
        r = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return _r(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)
    except Exception:                                           # noqa: BLE001
        return 0.0


def _best_state_index(doc) -> int:
    from chart_maps.gajjala import tab
    from chart_maps.gajjala_watch import tags as WT
    setups = doc.get("setups") if isinstance(doc.get("setups"), dict) else {}
    idx = [tab.TILE_STATES.index(setups[s]["state"]) for s in WT.carded_setups(doc)
           if (setups.get(s) or {}).get("state") in tab.TILE_STATES]
    return min(idx) if idx else len(tab.TILE_STATES)


def _listed_names(st, session, deps: Deps) -> list:
    """The two lists added 2026-12-13 (spec ptag rev 2 §3.2) — Ajay: "Add P tag to SI and Past A+ too..":
    the 🩳-listed read names (stored `ctx.si_ssr.hsi_text`) A–Z, then the past-A+ names WITH a read doc that session
    A–Z. NOT every read name. `deps.listed` raising → [] + ONE log line and `deps.aplus` is never called; `deps.listed`
    answering nothing → `deps.aplus` is never called; `deps.aplus` raising → the 🩳 names only + ONE log line."""
    try:
        docs = [d for d in (deps.listed(st, session) or []) if isinstance(d, dict)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: listed names unavailable: %s", type(exc).__name__)
        return []
    if not docs:
        return []
    hsi = sorted({h for h in (_house(d.get("symbol")) for d in docs if d.get("hsi") is True) if h})
    read_keys = {_fold(h) for h in (_house(d.get("symbol")) for d in docs) if h}
    try:
        ap = deps.aplus(session) or set()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: past A+ names unavailable: %s", type(exc).__name__)
        return hsi
    aplus = sorted({h for h in (_house(s) for s in ap) if h and _fold(h) in read_keys})
    return hsi + aplus


def names_for(db, st, session, now, deps: Deps) -> tuple:
    """(ordered names, n_cut, flags {SYM: {"on_board", "watch"}}). Watch names first (watch_names order), then the 🚩
    carded names not already listed by (best carded state's TILE_STATES index, symbol), then the 🩳-listed read names
    A–Z, then the past-A+ names with a read that session A–Z (`_listed_names`, 2026-12-13); de-duplicated on
    colls.fold; cut at C.MAX_NAMES (an added name is always cut before a Watch / carded one). A reader fault → the other
    lists only + ONE log line."""
    try:
        watch = [w for w in (_house(s) for s in (deps.watch_names(db, now) or [])) if w]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: watch names unavailable: %s", type(exc).__name__)
        watch = []
    try:
        docs = list(deps.carded(st, session) or [])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: carded names unavailable: %s", type(exc).__name__)
        docs = []
    carded = sorted(((_best_state_index(d), _house(d.get("symbol"))) for d in docs if _house(d.get("symbol"))))
    carded_keys = {_fold(s) for _i, s in carded}
    watch_keys = {_fold(s) for s in watch}
    added = _listed_names(st, session, deps)
    names: list = []
    seen: set = set()
    for s in watch + [s for _i, s in carded] + added:
        k = _fold(s)
        if k and k not in seen:
            seen.add(k)
            names.append(s)
    n_cut = max(0, len(names) - int(C.MAX_NAMES))
    names = names[:int(C.MAX_NAMES)]
    flags = {s: {"on_board": _fold(s) in carded_keys, "watch": _fold(s) in watch_keys} for s in names}
    return names, n_cut, flags


# ── the pass ─────────────────────────────────────────────────────────────────────────────────────────────────────
def run_pass(now=None, *, db=None, deps=None, dry=False, symbols=None) -> dict:
    """One child pass (module docstring steps 1–4 + the pass doc). Returns the pass doc on a claimed run, else {"state": off|closed|busy|
    no_db}."""
    deps = deps or _default_deps()
    if not enabled():
        return {"state": "off"}
    now = _utc(now)
    from chart_maps.gajjala import run as RUN
    from chart_maps.gajjala import tab
    if not RUN.in_window(now):
        return {"state": "closed"}
    session, is_today, _ = tab.session_for(now)
    if db is None:
        real = _real_db()
        db = store.DryDB(real) if dry else real
    if db is None:
        return {"state": "no_db"}
    lease = ST.GajjalaStore(colls={ST.STATE: db[C.COLL_STATE]})
    claim = lease.claim_lease(now, ST.LEASE_ON_DEMAND)
    if not claim:
        store.note_busy(db, now)
        log.info("gg tape tags: lease %s — busy", claim.why)
        return {"state": "busy"}
    t0 = deps.clock()
    try:
        return _claimed(db, now, session, is_today, deps, symbols, t0)
    finally:
        lease.release_lease(now + timedelta(seconds=max(0.0, deps.clock() - t0)), claim.token)


def _claimed(db, now, session, is_today, deps: Deps, symbols, t0: float) -> dict:
    siso = session.isoformat()[:10]
    now_et = now.astimezone(ET)
    st = _store()
    store.ensure_indexes(db)

    if symbols:                                                 # --dry-run --symbols: those names only, no flags
        names, seen = [], set()
        for s in symbols:
            h = _house(s)
            if h and _fold(h) not in seen:
                seen.add(_fold(h))
                names.append(h)
        n_cut, names = max(0, len(names) - int(C.MAX_NAMES)), names[:int(C.MAX_NAMES)]
        flags = {s: {"on_board": False, "watch": False} for s in names}
    else:
        names, n_cut, flags = names_for(db, st, session, now, deps)
    for s in names:
        try:
            store.ensure(db, siso, s, now)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: ensure %s failed: %s", s, type(exc).__name__)

    pm_counts = _pm_step(db, st, names, flags, session, is_today, now, now_et, deps)

    out = {"_id": C.PASS_DOC_ID, "at": now, "session": siso, "state": "ok", "names": len(names), "capped": n_cut,
           "pm": pm_counts, "wall_s": _r(deps.clock() - t0), "max_rss_mb": _max_rss_mb()}
    store.write_pass(db, out)
    log.info("gg tape tags: ok — %d names, %d 🅿️, %.1f s", out["names"], pm_counts.get("tagged", 0), out["wall_s"])
    return out


def _pm_step(db, st, names, flags, session, is_today, now, now_et, deps: Deps) -> dict:
    """🅿️ — stored numbers only (no fetch). Every fault is fenced: one log line, the name keeps its old block."""
    counts = {k: 0 for k in PM_KEYS}
    if not names:
        return counts
    PM = deps.pm or _pm()
    siso = session.isoformat()[:10]
    try:
        tags_by = deps.tags(names, session, is_today) or {}
        floats = deps.floats(names, session, now, tags_by) or {}
        pass_doc = deps.pass_doc(st)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pm inputs unavailable: %s", type(exc).__name__)
        return counts
    if not floats:
        # Review 2026-12-10: the float read is fail-soft ({} on a fault, one log line). An empty answer for a non-empty
        # list is a read fault, not "no float on file" — every name keeps its old block this pass.
        log.warning("gg tape tags: pm skipped — the float read answered nothing for %d names", len(names))
        return counts
    vols = {}
    for s in names:
        try:
            vols[s] = PM.pm_volume(s, siso, pass_doc, None)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: pm volume %s failed: %s", s, type(exc).__name__)
            vols[s] = None
    need = [s for s in names if vols.get(s) is None]
    tiles: dict = {}
    if need:
        try:
            tiles = deps.tiles(db, need) or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: watch tiles unavailable: %s", type(exc).__name__)
            tiles = {}
    for s in names:
        try:
            if s in need and tiles.get(s) is not None:
                vols[s] = PM.pm_volume(s, siso, pass_doc, tiles.get(s))
            blk, why = PM.block(s, vols.get(s), floats.get(s), now_et)
            store.set_pm(db, siso, s, blk, None if blk is not None else why, flags.get(s) or {}, now)
            key = "tagged" if blk is not None else why
            if key in counts:
                counts[key] += 1
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: pm %s failed: %s", s, type(exc).__name__)
    return counts


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _parse_now(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    d = datetime.fromisoformat(s)
    return d.replace(tzinfo=ET) if d.tzinfo is None else d


def main(argv=None) -> int:
    """--child (the cron spawn) | --dry-run [--json] [--now ISO] [--symbols A,B] [--passes N]."""
    ap = argparse.ArgumentParser(prog="chart_maps.gg_tags.runner")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--child", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--now")
    ap.add_argument("--symbols")
    ap.add_argument("--passes", type=int, default=1)
    a = ap.parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        if a.child:
            res = run_pass()
            log.info("gg tape tags child: %s", res.get("state"))
            return 0
        now = _parse_now(a.now) or datetime.now(timezone.utc)
        syms = [s.strip() for s in (a.symbols or "").split(",") if s.strip()] or None
        db = store.DryDB(_real_db())
        deps = _default_deps()
        for i in range(max(1, int(a.passes))):
            res = run_pass(now + timedelta(seconds=i * C.CADENCE_SEC), db=db, deps=deps, dry=True, symbols=syms)
            if a.json:
                print(json.dumps(res, default=str, sort_keys=True))
            else:
                print(f"pass {i + 1}: {res.get('state')} names {res.get('names')} "
                      f"🅿️ {(res.get('pm') or {}).get('tagged')} wall {res.get('wall_s')} s")
        return 0
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pass failed: %s", type(exc).__name__)
        return 1


if __name__ == "__main__":                                      # pragma: no cover
    sys.exit(main())
