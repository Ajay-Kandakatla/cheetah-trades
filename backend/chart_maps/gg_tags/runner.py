"""🏷 GG tape + premarket tags — the cron child (spec tapetags §3.4, package be-pass, 2026-12-10). INFO ONLY: nothing here
is a filter, sort, gate, push, alert, lane or Auto-Pilot input; it writes its own two collections and nothing else.

Spawned DETACHED at the END of the 🚩 cron pass (`python -m chart_maps.gg_tags.runner --child`, C.ARGV_CHILD — the
run_1m rule, never in-process). One pass:
  1. switch off → "off"; outside run.in_window → "closed"; session = tab.session_for(now).
  2. the GG5 lease over C.COLL_STATE with ST.LEASE_ON_DEMAND — the FREE-ONLY claim (no 240 s cron gap) [C8];
     held → note_busy + "busy". Released with the claim's token in `finally`.
  3. names: his 👀 Watch names (run_rules.watch_names order) → the 🚩 carded names not already listed, by
     (tab.TILE_STATES index of the best carded state, symbol); cut at C.MAX_NAMES; store.ensure for each.
  4. 🅿️ step, NO fetch: the stored pass pm_levels, else the Watch tile's stored 1-minute bars, over the float the card
     shows (gajjala_watch.float_read.section) → pm.block → store.set_pm.
  5. tape step: ROUNDS of hops ≤ QF.HOP_MAX_MIN from each name's cursor toward the pass target, workers() at a time,
     one hop in flight per name, each hop ONE compare-and-set (store.apply_hop); `read` only on the hop that reaches
     the target; a fault leaves the name at its last APPLIED hop; no hop STARTS after C.START_BY_SEC [C7].
  6. store.write_pass on every claimed run. State "degraded" when names > 0, no hop advanced and every name ended the
     pass on a fault (cost probe 2026-12-10); `errors` splits faults.error by class (refused / ssl / timeout / other).
`--dry-run`: the package's two collections in memory (store.DryDB), every other read real and read-only; writes NOTHING.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import socket
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import store as ST
from orderflow import qqq_flow as QF
from orderflow import tape as TP

from . import constants as C
from . import store

log = logging.getLogger("chart_maps.gg_tags.runner")
ET = ZoneInfo("America/New_York")

PROC_NAME = "gg tape tags"
FAULT_KEYS = ("rate_limited", "truncated", "error", "bad", "lost")
PM_KEYS = ("tagged", "no_float", "float_suspect", "no_volume")
ERROR_KEYS = ("refused", "ssl", "timeout", "other")       # faults.error split by exception class (cost probe 2026-12-10)
PASS_KEYS = ("_id", "at", "session", "target", "state", "names", "capped", "hops", "rounds", "retried", "prints",
             "behind", "faults", "errors", "pm", "wall_s", "pull_s", "sum_s", "max_hop_s", "max_rss_mb")
ENV_WORKERS = "GG_TAPE_TAGS_WORKERS"      # MEASUREMENT ONLY: an int 1..C.WORKERS LOWERS the hops in flight; else C.WORKERS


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


def _tr():
    from . import tape_read
    return tape_read


def _pm():
    from . import pm
    return pm


@dataclass
class Deps:
    fetch: Optional[Callable] = None          # None → tape_read.pull's own default (TP.fetch_trades at call time)
    clock: Callable = time.monotonic
    carded: Callable = store.carded_today     # (st, session) → [read doc]
    watch_names: Callable = _watch_names      # (db, now) → [SYM]
    tags: Callable = _tags                    # (names, session, is_today) → {SYM: tags block}
    floats: Callable = _floats                # (names, session, now, tags_by) → {SYM: float block}
    pass_doc: Callable = _pass_doc            # (st) → the 🚩 latest cron pass doc | None
    tiles: Callable = store.tiles_for         # (db, names) → {SYM: tile doc}
    tr: object = None                         # None → chart_maps.gg_tags.tape_read (tests fake it here)
    pm: object = None                         # None → chart_maps.gg_tags.pm (tests fake it here)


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


def workers() -> int:
    """Hops in flight this pass: C.WORKERS, or ENV_WORKERS when it is an int in [1, C.WORKERS] (it can only LOWER).
    Anything else (unset, blank, not an int, < 1, > C.WORKERS) → C.WORKERS. Read at pass start."""
    cap = max(1, int(C.WORKERS))
    raw = os.environ.get(ENV_WORKERS)
    if raw is None:
        return cap
    try:
        n = int(str(raw).strip())
    except ValueError:
        return cap
    return n if 1 <= n <= cap else cap


def _chain(exc, depth: int = 8) -> list:
    """exc and what it wraps (__cause__, __context__, urllib3 `.reason`, exception args), de-duplicated, bounded."""
    out, todo = [], [exc]
    while todo and len(out) < depth:
        e = todo.pop(0)
        if not isinstance(e, BaseException) or any(e is o for o in out):
            continue
        out.append(e)
        todo += [e.__cause__, e.__context__, getattr(e, "reason", None)]
        todo += [a for a in getattr(e, "args", ()) if isinstance(a, BaseException)]
    return out


def err_class(exc) -> str:
    """ERROR_KEYS word for a failed pull's exception, read from the CLASS (never the message) of exc and what it wraps:
    "refused" (a ConnectionRefusedError anywhere in the chain — checked first: urllib3's NewConnectionError subclasses
    ConnectTimeoutError) → "ssl" (ssl.SSLError, SSL EOF included, or a class named SSL*) → "timeout" (TimeoutError /
    socket.timeout, or a class whose own name holds "Timeout") → "other". None / not an exception → "other"."""
    chain = _chain(exc) if isinstance(exc, BaseException) else []
    if any(isinstance(e, ConnectionRefusedError) for e in chain):
        return "refused"
    if any(isinstance(e, ssl.SSLError) or type(e).__name__.startswith("SSL") for e in chain):
        return "ssl"
    if any(isinstance(e, (TimeoutError, socket.timeout)) or "Timeout" in type(e).__name__ for e in chain):
        return "timeout"
    return "other"


def _best_state_index(doc) -> int:
    from chart_maps.gajjala import tab
    from chart_maps.gajjala_watch import tags as WT
    setups = doc.get("setups") if isinstance(doc.get("setups"), dict) else {}
    idx = [tab.TILE_STATES.index(setups[s]["state"]) for s in WT.carded_setups(doc)
           if (setups.get(s) or {}).get("state") in tab.TILE_STATES]
    return min(idx) if idx else len(tab.TILE_STATES)


def names_for(db, st, session, now, deps: Deps) -> tuple:
    """(ordered names, n_cut, flags {SYM: {"on_board", "watch"}}). Watch names first (watch_names order), then the 🚩
    carded names not already listed by (best carded state's TILE_STATES index, symbol); de-duplicated on colls.fold;
    cut at C.MAX_NAMES. A reader fault → the other list only + ONE log line."""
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
    names: list = []
    seen: set = set()
    for s in watch + [s for _i, s in carded]:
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
    """One child pass (spec §3.4 steps 1–6). Returns the pass doc on a claimed run, else {"state": off|closed|busy|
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
    TR = deps.tr or _tr()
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

    out = {"_id": C.PASS_DOC_ID, "at": now, "session": siso, "target": None, "state": "ok", "names": len(names),
           "capped": n_cut, "hops": 0, "rounds": 0, "retried": 0, "prints": 0, "behind": 0,
           "faults": {k: 0 for k in FAULT_KEYS}, "errors": {k: 0 for k in ERROR_KEYS}, "pm": pm_counts,
           "wall_s": 0.0, "pull_s": 0.0, "sum_s": 0.0, "max_hop_s": 0.0, "max_rss_mb": 0.0}
    target = int(TR.target_m(now_et))
    out["target"] = QF._hm_s(target)
    _tape_step(db, siso, session, names, target, deps, TR, t0, now, out, n_workers=workers())
    out["wall_s"] = _r(deps.clock() - t0)
    out["max_rss_mb"] = _max_rss_mb()
    store.write_pass(db, out)
    log.info("gg tape tags: %s — %d names, %d hops, %d behind, %.1f s", out["state"], out["names"], out["hops"],
             out["behind"], out["wall_s"])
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


def _tape_step(db, siso, session, names, target: int, deps: Deps, TR, t0: float, now, out: dict, *,
               n_workers: Optional[int] = None) -> None:
    try:
        docs = store.load(db, siso, names)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: load failed: %s", type(exc).__name__)
        out["state"], out["behind"] = "error", len(names)
        return
    pend: dict = {}
    for s in names:
        d = docs.get(str(s).upper())
        if d is None:
            continue
        pend[s] = {"cursor_m": QF._min(d.get("cursor") or QF.TAPE_OPEN), "carry": d.get("carry"),
                   "fine": (d.get("fails") or {}).get("last_why") == "truncated",
                   "b": dict(d.get("b") or {}), "bursts": list(d.get("bursts") or [])}

    def hop(sym: str, p: dict) -> dict:
        if deps.clock() - t0 > C.START_BY_SEC:
            return {"budget": True}
        start = p["cursor_m"]
        end = min(target, start + QF.HOP_MAX_MIN)
        h0 = deps.clock()
        try:
            res = TR.pull(sym, session, start, end, fine=p["fine"], fetch=deps.fetch) or {}
        except Exception as exc:                                # noqa: BLE001 — pull never raises; fenced anyway
            res = {"ok": False, "why": "error", "err": err_class(exc)}
            log.warning("gg tape tags: pull %s raised %s", sym, type(exc).__name__)
        h1 = deps.clock()
        r = {"pull_s": h1 - h0, "sum_s": 0.0, "retried": bool(res.get("retried"))}
        if not res.get("ok"):
            why = res.get("why") or "error"
            store.note_fail(db, siso, sym, why, now)
            # The house fetch (tape.fetch_trades → massive_pages._pull_window) swallows the exception into a window
            # status, so a failed pull that RETURNED carries no class → "other".
            return dict(r, fault=why if why in FAULT_KEYS else "error", err=res.get("err") or "other", hop_s=h1 - h0)
        trades = res.get("trades")
        try:
            rows, carry, bursts = TR.sum_hop(trades, p["carry"], session)
        except ValueError:
            store.note_fail(db, siso, sym, "bad", now)
            return dict(r, fault="bad", sum_s=deps.clock() - h1, hop_s=deps.clock() - h0)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: sum %s raised %s", sym, type(exc).__name__)
            store.note_fail(db, siso, sym, "error", now)
            return dict(r, fault="error", err=err_class(exc), sum_s=deps.clock() - h1, hop_s=deps.clock() - h0)
        h2 = deps.clock()
        merged = {"b": {**p["b"], **(rows or {})}, "cursor": QF._hm_s(end),
                  "bursts": (p["bursts"] + list(bursts or []))[-TP.BURSTS_MAX:]}
        read = None
        if end == target:
            try:
                read = TR.read_of(sym, merged, end)
            except Exception as exc:                            # noqa: BLE001
                log.warning("gg tape tags: read %s raised %s", sym, type(exc).__name__)
                store.note_fail(db, siso, sym, "error", now)
                return dict(r, fault="error", err=err_class(exc), sum_s=h2 - h1, hop_s=deps.clock() - h0)
        if not store.apply_hop(db, siso, sym, QF._hm_s(start), QF._hm_s(end), rows or {}, carry, list(bursts or []),
                               read, now):
            return dict(r, fault="lost", sum_s=h2 - h1, hop_s=deps.clock() - h0)
        return dict(r, ok=True, end=end, carry=carry, merged=merged, sum_s=h2 - h1, hop_s=deps.clock() - h0,
                    prints=0 if trades is None else int(len(trades)))

    active = [s for s in names if s in pend and pend[s]["cursor_m"] < target]
    stopped = False
    faulted: set = set()
    advanced = 0
    with ThreadPoolExecutor(max_workers=max(1, int(n_workers if n_workers is not None else C.WORKERS))) as ex:
        while active and not stopped:
            futs = [(s, ex.submit(hop, s, pend[s])) for s in active]
            nxt, started = [], 0
            for s, f in futs:
                r = f.result()
                if r.get("budget"):
                    stopped = True
                    continue
                started += 1
                out["hops"] += 1
                out["retried"] += 1 if r.get("retried") else 0
                out["pull_s"] += r.get("pull_s") or 0.0
                out["sum_s"] += r.get("sum_s") or 0.0
                out["max_hop_s"] = max(out["max_hop_s"], r.get("hop_s") or 0.0)
                if r.get("fault"):
                    out["faults"][r["fault"]] += 1
                    if r["fault"] == "error":
                        err = r.get("err")
                        out["errors"][err if err in ERROR_KEYS else "other"] += 1
                    faulted.add(s)
                    continue
                advanced += 1
                out["prints"] += r.get("prints") or 0
                p = pend[s]
                p["cursor_m"], p["carry"] = r["end"], r["carry"]
                p["b"], p["bursts"] = r["merged"]["b"], r["merged"]["bursts"]
                if p["cursor_m"] < target:
                    nxt.append(s)
            out["rounds"] += 1 if started else 0
            active = nxt
    out["behind"] = sum(1 for s in names if s not in pend or pend[s]["cursor_m"] < target)
    if stopped:
        out["state"] = "budget"
    elif names and advanced == 0 and all(s in faulted for s in names):
        out["state"] = "degraded"
    out["pull_s"], out["sum_s"], out["max_hop_s"] = _r(out["pull_s"]), _r(out["sum_s"]), _r(out["max_hop_s"])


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
                print(f"pass {i + 1}: {res.get('state')} names {res.get('names')} hops {res.get('hops')} "
                      f"behind {res.get('behind')} wall {res.get('wall_s')} s")
        return 0
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pass failed: %s", type(exc).__name__)
        return 1


if __name__ == "__main__":                                      # pragma: no cover
    sys.exit(main())
