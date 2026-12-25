"""🏎️ Dual Momentum tab on Chart Maps (Ajay 2026-09-29).

The asks, verbatim:
  "Can you pull these in to chart maps and add the demand zones logic to
   these? https://pounce.ajaykandakatla.dev/dual-momentum"
  "I want a toggle and also the check boxes we have like AMD and supple and
   demand zones computing and also key levels"

THE POPULATION is the Dual Momentum page's own engine,
`sepa.dual_momentum.compute`, with the engine's own defaults (the page's
defaults) — the same picks in the same rank. Nothing here re-ranks, re-weights
or re-gates them; the SPY-12m hurdle is his pending call and is untouched.

ONE ZONE ENGINE. The band is `bounce_room.demand_read` over the stored
board-geometry docs (`zone_store`), the room is `room_floor.room_block /
room_stat` (the demand boards' tile wording), and the gate read is the 🎯
`enterable` read — `alert_gates.room_gate` + `demand_proximity_gate` + the
floor read — copied off the tile, never recomputed here and never loosened.

THE MEMO. `compute()` costs ~4-6 s (one price read per scanned name), so the
result is memoised per scan generation (the `latest.json` mtime) and ET date,
built in a daemon thread (the key_levels_tab pattern) and served
stale-while-revalidate. `MEMO_TTL_SEC` is cache freshness only, never a rule.

WRITES: this module writes nothing — no Mongo, no file. The engine's own
`prices.load_prices` may fetch and cache a cold symbol, exactly as the Dual
Momentum page does today on every request.

UNMEASURED: no study in this app says a dual-momentum leader sitting near a
demand band does better than one that is not. Nothing here gates a scan,
pushes a phone, sizes a position or enters a lane.

THE FILTERS (Ajay 2026-09-29, verbatim): "Can you add AMD raided and near
demand zone and near lower Key level filters to dual momentum please".
The three filters are VIEWS over existing reads — 🌀 the AMD Raided tab's own
stored sweep grade (`rotation.hottest_amd.attach`, MEASURED INVERTED on its
own claim), 📍 the 🎯 gate's own proximity read copied onto `dm_zone`, and 🔑
the Key Levels tab's own `build` / `rank` (UNMEASURED; the 1% cut is his
call). They narrow the leaders shown; they gate nothing, push nothing, sort
nothing and enter no lane.

⏭️ NEXT IN LINE (Ajay 2026-12-19, "for 2 Yes"). The memo asks the engine ONCE
for `dm_next.engine_top_n(pool)` picks and slices: `picks` stays the tab's pool
(same ranks — the rank does not depend on `top_n`), `next` holds ranks
pool+1 .. NEAR_MULT*pool (`dm_next.split`). `next_streak` is the sessions
ledger's read (`dm_next_store.streaks`: ONE find, no price frame) for those
names. The board turns them into the served fact block (`dm_next.block`);
it gates, sorts, pushes and alerts nothing. This module still writes nothing.

📝 SURGE AND BREAKOUT NOTES (Ajay 2026-12-20). One more guarded step in
`build`: `chart_maps.dm_surges.build` over the pool's symbols (cached frames
and cached catalyst sources only, never a fetch, never a write), stored on the
entry as `surges` + `surge_read_ms`. A failure is a warning and `surges: None`;
the tab still builds. The board copies the stored notes onto the shown tiles
after the bar attach and never mutates them. UNMEASURED, display only.

V2 (spec 2026-12-24 §5.1, WP-C). Only while `sepa.antonacci.constants.DM_V2_ON`
is on (False; read at call time through `sepa.dual_momentum.served_version`):
the memo key gains "v2", the last session and the split-evidence stamp
(`v2_key`), `build` asks the engine for `version="v2"` with the
Treasury-bill series read here (`read_bill`, read-only, one find on
`antonacci_inputs` through the price cache's own handle; nothing stored = "bill
not loaded" = regime unknown, no active picks) and keeps the engine's
`research[]`, `needs_deal_check[]` and status counts on the entry. The tiles
are the engine's picks when the market is risk-on, else its research names
(unranked, a muted "research only" chip, never a rank chip coloured good).
Status, reasons and tags are the engine's (`sepa.eligibility.judge`), copied,
never recomputed. Names nobody has deal-checked are counted in one line and
never drawn [his answer 4]. Flag off: every byte of the payload is v1's.

V2 READS (refix 2026-12-25). `engine_kwargs("v2")` also hands the engine the
price cache's `{frame, cached_at}` docs (`read_frame` = `prices.
cached_frame_meta`, a read, never a fetch) so a bar is closed by the store
stamp — the same proof MCP uses — and the one shared splits reader
(`sepa.dual_momentum.read_splits`), so a split on file blocks the same name on
the page, this tab and MCP.
"""
from __future__ import annotations

import copy
import inspect
import logging
import math
import threading
import time
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from supply_demand import alert_gates as AG
from supply_demand import turning_bullish as TB

log = logging.getLogger("chart_maps.dual_momentum_tab")

ET = ZoneInfo("America/New_York")

MARK = "\U0001F3CE️"                    # 🏎️ (VS16 included — FE literal must match)
MEASURED = False
MEMO_TTL_SEC = 30 * 60                        # cache freshness, NOT a rule
# After a FAILED build the tab serves the failure (state "error" / "no_scan")
# and retries at most once per FAIL_RETRY_SEC, instead of "warming" forever
# with a fresh full compute() on every 10-s poll. Retry cadence, NOT a rule.
FAIL_RETRY_SEC = 5 * 60
SORT_NEAREST_DEMAND = "nearest_demand"
DEFAULT_SORT_LABEL = f"{MARK} Dual-momentum rank"
NEAREST_SORT_LABEL = "\U0001F4CD Nearest demand first"   # 📍
# 💰 market cap order (Ajay 2026-09-29: "Also a sort by market cap please").
# Two tab-scoped keys so the direction lives in `?sort=` like the toggle:
# largest first is the first click, smallest first the second. Display only.
SORT_MARKET_CAP = "market_cap"
SORT_MARKET_CAP_ASC = "market_cap_asc"
CAP_SORTS = (SORT_MARKET_CAP, SORT_MARKET_CAP_ASC)
TAB_SORTS = (SORT_NEAREST_DEMAND,) + CAP_SORTS          # every key only this tab honours
MARKET_CAP_LABEL = "\U0001F4B0 Market cap \u2014 largest first"      # 💰
MARKET_CAP_ASC_LABEL = "\U0001F4B0 Market cap \u2014 smallest first"
RANK_CHIP_FMT = MARK + " #{rank} dual momentum"          # IDENT rung (FE prefix "🏎️ #")
NO_BAND_TEXT = "→ no demand band under the price"
NO_DOC_TEXT = "→ no demand band — no stored bands for this name"
NO_PRINT_TEXT = "→ no print to read the bands against"
PAGE_ROUTE = "/dual-momentum"
COUNT_KEYS = ("pool", "with_band", "no_band", "no_doc", "no_print",
              "held", "swept", "broken", "floor_unknown", "dropped_thin", "shown")
FLOOR_UNKNOWN = "unknown"
# The floor-state vocabulary is sd_liquidity.find_sweep's (sd_liquidity.py:91
# intact, :144 swept, :159 broken) plus alert_gates.sweep_read's "broken"
# (alert_gates.py:762). Held = AG.FLOOR_HELD_STATES. A test pins these
# literals against that source.
FLOOR_ORDER = {"swept": 2, "broken": 3}       # held -> 0, unknown -> 1, any other state -> 3

NOTE = (f"{MARK} UNMEASURED — no study in this app says a dual-momentum leader "
        "sitting near a demand band does better than one that is not. The zone read, "
        "the \U0001F3AF gate read and the \U0001F4CD order are the same ones the demand "
        "boards use; nothing here gates a scan, pushes a phone, sizes a position or "
        "enters a lane.")
WARMING_NOTE = (f"{MARK} Ranking every name the way the Dual Momentum page does — "
                "the charts appear here as soon as it lands; you don't need to refresh.")
NO_SCAN_NOTE = "no SEPA scan on disk yet — run a scan first"
ERROR_NOTE_FMT = (f"{MARK} The Dual Momentum ranking could not be built ({{reason}}). "
                  "It is retried every {mins} minutes — this is not a warming state.")
EMPTY_NOTE = f"{MARK} No name passes absolute momentum right now."
NEAREST_SORT_UNAVAILABLE = ("No demand band under any of these leaders — the board "
                            "is showing the dual-momentum rank.")
SPY_MISSING = "—"
DISCLAIMER = ("Leaders ranked by the Dual Momentum page's own engine; bands from the "
              "demand engine (board geometry). UNMEASURED together. Not advice.")

_NO_TEXT = {"no_band": NO_BAND_TEXT, "no_doc": NO_DOC_TEXT, "no_print": NO_PRINT_TEXT}

# ── v2 (DM_V2_ON) words — served only when the engine answered v2 ─────────────────────────────────────────────────
V2 = "v2"
POOL_PICKS = "picks"                          # risk-on: the engine's ranked picks
POOL_RESEARCH = "research"                    # defensive / not known: the engine's research names, unranked
RESEARCH_CHIP = MARK + " research only"
V2_EMPTY_NOTE = f"{MARK} No name passes every Dual Momentum check right now."
NDC_LINE_FMT = ("Needs a deal check: {n} — they pass every other check, but nobody has checked them for a pending "
                "deal. They are listed on the Dual Momentum page and never drawn here.")

# ONE newest entry: {"key": (generation, et_date_iso, pool_n), "entry": {...}}
_memo: dict = {}
_warming: set = set()
# ONE newest failure: {"key": (generation, et_date_iso, pool_n), "ts", "reason", "no_scan"}
_failed: dict = {}
_lock = threading.Lock()
# ONE newest 🔑 pool entry for the filter read: {"key": (session_iso,
# generation, syms, universe), "entry", "ts"} — see `_kl_pool_entry`.
_kl_memo: dict = {}


def _f(v) -> Optional[float]:
    """A finite float or None (NaN never reaches JSON)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _et(now: Optional[datetime]) -> datetime:
    now = now or datetime.now(ET)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ET)
    return now.astimezone(ET)


# ---------------------------------------------------------------------------
# the memo
# ---------------------------------------------------------------------------
def scan_generation() -> Optional[int]:
    """The scan file's mtime (seconds), or None when no scan is on disk."""
    try:
        from sepa import scanner
        return int(scanner.LATEST_PATH.stat().st_mtime)
    except (FileNotFoundError, OSError):
        return None
    except Exception as exc:                                    # noqa: BLE001
        log.debug("dual momentum tab: scan generation unreadable: %s", exc)
        return None


def _engine_min_rs(fn) -> float:
    """The engine's OWN default RS floor (the page's default) — read off its
    signature, never retyped here."""
    try:
        d = inspect.signature(fn).parameters["min_rs_rank"].default
        return float(d) if d is not inspect.Parameter.empty else 0.0
    except (KeyError, TypeError, ValueError):
        return 0.0


def served_version() -> str:
    """"v2" only while DM_V2_ON is on, read now — the same answer as `sepa.dual_momentum.served_version` (test-pinned),
    read off the switch module so a v1 request never imports the engine early."""
    from sepa.antonacci.constants import dm_v2_on
    return V2 if dm_v2_on() else "v1"


def read_bill():
    """The Treasury-bill series stored in `antonacci_inputs` (`sepa.bills.read_stored`), read through the price
    cache's own Mongo handle. READ ONLY. None when nothing is stored, Mongo is down or the read fails: the engine then
    says "Treasury-bill rate not loaded" (regime unknown, no active pick) — a missing bill is never a pass."""
    try:
        from sepa import bills
        from sepa import prices
        coll = prices._get_mongo()
        if coll is None:
            return None
        return bills.read_stored(coll.database)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum v2: Treasury-bill read failed: %s", exc)
        return None


def read_frame(symbol: str):
    """`{frame, cached_at}` of the symbol's ONE price-cache doc (`sepa.prices.cached_frame_meta`): a read, never a
    fetch, never a write. None when nothing is stored. The engine closes its bars by the stamp, as MCP does."""
    from sepa import prices
    return prices.cached_frame_meta(symbol)


def read_splits(symbols):
    """The splits on file of `symbols` — the engine's one shared reader (`sepa.dual_momentum.read_splits`), on the
    price cache's own database, each name with the evidence of which days were read. Raises when the store cannot be
    read (the engine then blocks every name "splits_not_read", fail closed, R2 2026-12-25)."""
    from sepa import dual_momentum as DM
    return DM.read_splits(symbols)


KEY_UNREAD = "unread"


def v2_key(now: Optional[datetime] = None) -> tuple:
    """(V2, last session, split-evidence digest): the v2 part of the memo key (2026-12-25). A new session or any change
    of the stored split evidence (`sepa.dual_momentum.splits_stamp`) makes the held entry another key's, so it is
    rebuilt. A session or a stamp that cannot be read is its own value, so its answer is replaced once it can be."""
    from sepa import deal_status as DS
    from sepa import dual_momentum as DM
    session = DM.session_or_none(DS.as_moment(now))
    try:
        digest = DM.splits_stamp()[-1]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum v2: split evidence stamp unreadable: %s", type(exc).__name__)
        digest = KEY_UNREAD
    return V2, session.isoformat() if session is not None else KEY_UNREAD, digest


def engine_kwargs(version: str) -> dict:
    """The extra engine keywords of a served version: none for v1; for v2 `version`, the bill, the stamped frames
    (`read_frame`) and the splits reader (`read_splits`). ONE reader for the page (`main.py` /sepa/dual-momentum)
    and this tab, so the two ask the engine the same question MCP asks."""
    if version != V2:
        return {}
    return {"version": V2, "bill": read_bill(), "frame_fn": read_frame, "splits_fn": read_splits}


def _v2_row(p: dict) -> dict:
    """The few fields a needs-deal-check name keeps on the entry (the engine's, copied)."""
    return {k: copy.deepcopy(p.get(k)) for k in ("symbol", "name", "score", "return_12m", "rs_rank", "status",
                                                  "reasons", "tags", "rank", "rank_12_1", "return_12_1")}


class EngineNoScan(RuntimeError):
    """The engine answered `error: "no_scan"` (a scan file with no rows)."""


def _next_streak(syms, lo, hi):
    """The sessions ledger's read for the next-in-line names (lazy import)."""
    from chart_maps import dm_next_store
    return dm_next_store.streaks(syms, lo=lo, hi=hi)


def _surge_notes(syms):
    """📝 The surge / breakout notes for the pool (lazy import)."""
    from chart_maps import dm_surges
    return dm_surges.build(syms)


def build(pool_n: int, *, compute_fn=None, scan_fn=None, streak_fn=None,
          surge_fn=None, version: Optional[str] = None) -> dict:
    """ONE engine call with the page's defaults (only `top_n` differs; the
    rank does not depend on it) + ONE scan read for the pool's rows.
    WIDENED 2026-12-19 (⏭️ next in line): the call asks for
    `dm_next.engine_top_n(pool_n)` and slices — `picks` = ranks 1..pool_n,
    `next` = the band below it, `next_streak` = the ledger read for `next`.

    Raises RuntimeError on an engine error or an empty engine answer (no rows
    or no picks list), so a failed build is never memoised. An engine answer
    with rows but no pick is a real answer (EMPTY_NOTE), not an error.

    `version` (None = `served_version()` now): "v2" asks the engine for v2 (see the module text) and keeps its
    research / needs-deal-check lists; anything else is the v1 call, unchanged."""
    from chart_maps import dm_next as DN
    t0 = time.time()
    pool = int(pool_n)
    min_rs_fn = None
    if compute_fn is None:
        from sepa import dual_momentum as DM
        compute_fn = DM.compute
        min_rs_fn = DM.compute
    ver = served_version() if version is None else version
    if ver == V2:
        res = compute_fn(top_n=DN.engine_top_n(pool), **engine_kwargs(V2))
    else:
        res = compute_fn(top_n=DN.engine_top_n(pool))
    if isinstance(res, dict) and res.get("error") == "no_scan":
        raise EngineNoScan("dual momentum tab: the engine answered 'no_scan' — not memoising")
    if not isinstance(res, dict) or res.get("error"):
        raise RuntimeError("dual momentum tab: the engine answered %r — not memoising"
                           % ((res or {}).get("error") if isinstance(res, dict) else res))
    rows = res.get("rows")
    picks = res.get("picks")
    if not isinstance(rows, list) or not rows or not isinstance(picks, list):
        raise RuntimeError("dual momentum tab: the engine returned no rows — not memoising")
    if scan_fn is None:
        from sepa import scanner
        scan_fn = scanner.load_latest
    v2 = ver == V2 and res.get("served_version") == V2
    pool_kind = None
    if v2:
        state = (res.get("regime") or {}).get("state")
        pool_kind = POOL_PICKS if state == "risk_on" else POOL_RESEARCH
        source = picks if pool_kind == POOL_PICKS else [r for r in (res.get("research") or []) if isinstance(r, dict)]
        top, near = DN.split(source, pool)
    else:
        top, near = DN.split(picks, pool)
    want = {str(p.get("symbol") or "").upper() for p in top}
    scan_rows: dict = {}
    try:
        latest = scan_fn() or {}
        for r in latest.get("all_results") or []:
            sym = str((r or {}).get("symbol") or "").upper() if isinstance(r, dict) else ""
            if sym and sym in want:
                scan_rows[sym] = r
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum tab: scan rows unavailable: %s", exc)
    min_rs = _engine_min_rs(min_rs_fn or compute_fn)
    eligible = sum(1 for r in rows if isinstance(r, dict) and r.get("abs_mom_pass")
                   and (_f(r.get("rs_rank")) or 0.0) >= min_rs)
    if v2:
        eligible = None                         # v2 serves the engine's own status counts instead
    streak = None
    next_ms = 0.0
    if near:
        lo, hi = DN.band(pool)
        t1 = time.time()
        try:
            streak = (streak_fn or _next_streak)(
                [str(p.get("symbol") or "").upper() for p in near], lo, hi)
        except Exception as exc:                                # noqa: BLE001
            log.warning("dual momentum tab: next-in-line sessions unreadable: %s", exc)
            streak = None
        next_ms = round((time.time() - t1) * 1000.0, 2)
    # 📝 surge / breakout notes (2026-12-20) — guarded: a failure never fails the build
    t2 = time.time()
    try:
        surges = (surge_fn or _surge_notes)(
            [str(p.get("symbol") or "").upper() for p in top])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum tab: surge notes unavailable: %s", exc)
        surges = None
    surge_ms = round((time.time() - t2) * 1000.0, 2)
    now_ts = time.time()
    log.info("dual momentum tab: built in %.2fs — %d in the pool, %d next in line, "
             "next-in-line read %.1f ms", now_ts - t0, len(top), len(near), next_ms)
    entry = {"key": None, "built_ts": now_ts,
            "built_at": datetime.fromtimestamp(now_ts, tz=ET).isoformat(timespec="seconds"),
            "generated_at": res.get("generated_at"),
            "generated_at_iso": res.get("generated_at_iso"),
            "scan_generated_at": res.get("scan_generated_at"),
            "regime": res.get("regime"),
            "gate_lookback_days": res.get("gate_lookback_days"),
            "universe_size": res.get("universe_size"),
            "eligible": eligible,
            "picks": top,
            "next": near,
            "next_streak": streak,
            "next_read_ms": float(next_ms),
            "surges": surges,
            "surge_read_ms": float(surge_ms),
            "scan_rows": scan_rows}
    if v2:
        ndc = [_v2_row(r) for r in (res.get("needs_deal_check") or []) if isinstance(r, dict)]
        entry.update(served_version=V2, pool_kind=pool_kind,
                     research_header=res.get("research_header") if pool_kind == POOL_RESEARCH else None,
                     needs_deal_check=ndc, needs_deal_check_count=int(res.get("needs_deal_check_count") or 0),
                     status_counts=dict(res.get("counts") or {}), order_note=res.get("order_note"),
                     rank_12_1_note=res.get("rank_12_1_note"), gate_label=res.get("gate_label"),
                     bill=copy.deepcopy(res.get("bill")), as_of=res.get("as_of"))
    return entry


def _spawn(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _newer(a: tuple, b: tuple) -> bool:
    """Is key `a` a NEWER scan generation / date than key `b`?"""
    return (a[0], a[1]) > (b[0], b[1])


def _store(key: tuple, entry: dict) -> bool:
    """Store unless the memo already holds a NEWER key (a late build for an
    older generation never overwrites a newer one). Call under `_lock`."""
    held = _memo.get("key")
    if held is not None and _newer(held, key):
        log.info("dual momentum tab: dropped a late %s build (memo holds %s)", key, held)
        return False
    entry["key"] = list(key)
    _memo.clear()
    _memo.update(key=key, entry=entry)
    return True


def _record_failure(key: tuple, exc: BaseException) -> None:
    """Remember the newest failure (call under `_lock`)."""
    _failed.clear()
    _failed.update(key=key, ts=time.time(), reason=str(exc)[:200],
                   no_scan=isinstance(exc, EngineNoScan))


def _clear_failure(key: tuple) -> None:
    """A successful build for `key` forgets its failure (call under `_lock`)."""
    if _failed.get("key") == key:
        _failed.clear()


def _failure(key: tuple) -> Optional[dict]:
    """The recorded failure for `key`, or None (call under `_lock`)."""
    return dict(_failed) if _failed.get("key") == key else None


def _warm(key: tuple) -> None:
    def _work():
        try:
            entry = build(key[2], version=V2) if len(key) > 3 and key[3] == V2 else build(key[2])
            with _lock:
                _store(key, entry)
                _clear_failure(key)
        except Exception as exc:                                # noqa: BLE001
            log.warning("dual momentum tab: build failed for %s: %s", key, exc)
            with _lock:
                _record_failure(key, exc)
        finally:
            with _lock:
                _warming.discard(key)

    with _lock:
        if key in _warming:
            return
        _warming.add(key)
    _spawn(_work, f"dual-momentum-tab-{key[0]}-{key[1]}")


def _servable(held_key: Optional[tuple], entry: Optional[dict], key: tuple) -> bool:
    """May the held entry be shown for `key`, fresh or not? v1: always. v2: only when its version, session and split
    evidence are `key`'s own, so an old day's green market or picks never outlive them while a rebuild runs or fails;
    and never a risk-on entry while the session is not known (a build that saw the calendar come back)."""
    if entry is None:
        return False
    if len(key) <= 3:
        return True
    if tuple(held_key or ())[3:] != key[3:]:
        return False
    return not (key[4] == KEY_UNREAD and (entry.get("regime") or {}).get("risk_on"))


def cached_or_warm(*, now: datetime, pool_n: int, sync: bool = False) -> dict:
    """{"state": "ready"|"warming"|"no_scan"|"error", "entry"[, "reason"]}.
    Key = (scan generation, ET date, pool_n), under v2 + `v2_key`. No scan on disk -> no_scan (the
    engine is never called). Held + same key + fresh -> ready. Held but
    another key or older than MEMO_TTL_SEC -> ready with the HELD entry and
    ONE background rebuild. Nothing held -> ONE background build, warming.
    Under v2 a held entry of another version, session or split evidence counts as nothing held (`_servable`).

    A FAILED build for this key is served as the failure — "no_scan" when the
    engine answered `no_scan`, else "error" with the reason — never as
    "warming"; it is retried at most once per FAIL_RETRY_SEC (a held entry
    keeps being served meanwhile). `sync=True` builds inline (tests) and
    re-raises a failure after recording it."""
    gen = scan_generation()
    if gen is None:
        return {"state": "no_scan", "entry": None}
    key = (gen, _et(now).date().isoformat(), int(pool_n))
    if served_version() == V2:
        key = key + v2_key(_et(now))                 # a flag flip never serves the other version's entry as fresh
    with _lock:
        held_key, entry = _memo.get("key"), _memo.get("entry")
    if not _servable(held_key, entry, key):
        entry = None
    fresh = (entry is not None and held_key == key
             and (time.time() - float(entry.get("built_ts") or 0)) < MEMO_TTL_SEC)
    if fresh:
        return {"state": "ready", "entry": entry}
    if sync:
        try:
            built = build(key[2], version=V2) if len(key) > 3 else build(key[2])
        except Exception as exc:
            with _lock:
                _record_failure(key, exc)
            raise
        with _lock:
            _store(key, built)
            _clear_failure(key)
        return {"state": "ready", "entry": built}
    with _lock:
        failed = _failure(key)
    backing_off = (failed is not None
                   and (time.time() - float(failed.get("ts") or 0)) < FAIL_RETRY_SEC)
    if not backing_off:
        _warm(key)
    if entry is not None:
        return {"state": "ready", "entry": entry}
    if failed is not None:
        if failed.get("no_scan"):
            return {"state": "no_scan", "entry": None}
        return {"state": "error", "entry": None, "reason": failed.get("reason") or "unknown"}
    return {"state": "warming", "entry": None}


# ---------------------------------------------------------------------------
# the zone read — PURE, from the ONE engine's outputs
# ---------------------------------------------------------------------------
def floor_state_word(floor_state) -> str:
    """The raw floor state, stripped and lowercased. None / blank ->
    FLOOR_UNKNOWN. Never collapses one state into another."""
    if floor_state is None:
        return FLOOR_UNKNOWN
    s = str(floor_state).strip().lower()
    return s or FLOOR_UNKNOWN


def floor_rank(word) -> int:
    """held 0 · unknown 1 · swept 2 · broken 3 · any other state 3."""
    if word in AG.FLOOR_HELD_STATES:
        return 0
    if word == FLOOR_UNKNOWN:
        return 1
    return FLOOR_ORDER.get(word, 3)


def _band_txt(demand: dict) -> str:
    return f"{float(demand['lo']):.2f}–{float(demand['hi']):.2f}"


def zone_read(px, doc, enterable, *, prev_close=None) -> dict:
    """The `dm_zone` block. The print is the 🎯 read's own (one print for both
    reads); `doc` is the SAME dict the builder handed `attach_enterable`, so
    `demand` lo/hi equal `enterable.band` by construction. The gate fields are
    COPIED from the 🎯 read, never recomputed."""
    from supply_demand import bounce_room, room_floor

    en = enterable if isinstance(enterable, dict) else {}
    pr = en.get("print") if isinstance(en.get("print"), dict) else {}
    p = _f(pr.get("px"))
    src = pr.get("source")
    if p is None:
        p, src = _f(px), "scan"
    src = src or "scan"
    gates = en.get("gates") if isinstance(en.get("gates"), dict) else {}
    raw_floor = gates.get("floor_state")
    gate = ({"verdict": en.get("verdict"), "room_ok": gates.get("room_ok"),
             "prox_ok": gates.get("prox_ok")} if en else None)
    d = doc if isinstance(doc, dict) else {}
    base = {"demand": None, "room": None, "room_stat": room_floor.room_stat(None),
            "floor": floor_state_word(raw_floor), "floor_state": raw_floor,
            "floor_held": floor_state_word(raw_floor) in AG.FLOOR_HELD_STATES,
            "gate": gate, "print": {"px": None if p is None or p <= 0 else p, "source": src}}
    if not d.get("bands"):
        reason = "no_doc"
    elif p is None or p <= 0:
        reason = "no_print"
    else:
        demand = bounce_room.demand_read(p, d)
        if demand is None:
            reason = "no_band"
        else:
            basis = "live" if src == "live" else "scan"
            room = room_floor.room_block(p, d.get("bands") or [], demand, prev_close, basis)
            z = {**base, "reason": "ok", "demand": demand, "room": room,
                 "room_stat": room_floor.room_stat(room)}
            z["text"] = zone_text(z)
            return z
    z = {**base, "reason": reason}
    z["text"] = zone_text(z)
    return z


def zone_text(zone: dict) -> str:
    """The zone half of the tile sentence."""
    dem = (zone or {}).get("demand")
    if (zone or {}).get("reason") != "ok" or not isinstance(dem, dict):
        return _NO_TEXT.get((zone or {}).get("reason"), NO_BAND_TEXT)[2:]
    if dem.get("in_band"):
        where = f"in its demand band {_band_txt(dem)}"
    else:
        where = f"{float(dem['distance_pct']):.2f}% above its demand band {_band_txt(dem)}"
    from supply_demand import room_floor
    room = zone.get("room_stat") or room_floor.room_stat(None)
    return f"{where} · room {room} · floor {zone.get('floor') or FLOOR_UNKNOWN}"


def nearest_demand_key(zone, rank, symbol) -> tuple:
    """📍 intact -> unknown -> swept -> broken -> no band; closest first
    inside a group; then the page's rank; then the symbol."""
    r = int(rank) if _f(rank) is not None else 10 ** 6
    dem = (zone or {}).get("demand")
    if not isinstance(dem, dict) or _f(dem.get("distance_pct")) is None:
        return (4, 0.0, r, str(symbol or ""))
    return (floor_rank((zone or {}).get("floor") or FLOOR_UNKNOWN),
            float(dem["distance_pct"]), r, str(symbol or ""))


def rank_key(rank, symbol) -> tuple:
    r = int(rank) if _f(rank) is not None else 10 ** 6
    return (r, str(symbol or ""))


def market_cap_key(cap, rank, symbol, *, largest_first: bool = True) -> tuple:
    """💰 known caps first — largest (or smallest) first; a name with no
    cached cap (None / NaN / not positive) sorts LAST in BOTH directions;
    ties -> the page's rank, then the symbol."""
    r = int(rank) if _f(rank) is not None else 10 ** 6
    c = _f(cap)
    if c is None or c <= 0:
        return (1, 0.0, r, str(symbol or ""))
    return (0, -c if largest_first else c, r, str(symbol or ""))


def market_caps(syms, *, caps_fn=None) -> dict:
    """{SYM: cap or None} — the app's ONE cached cap: the weekly shares cache
    read through `catalysts.promo_circuit.market_caps_for` (the reader the
    demand / zone-edge cap gates and the 🪜 band note use; its stored
    `market_cap` is the field `trading.safety_floor` reads for the cap
    floor). `cap=0` cuts its provider tail — a render never becomes one
    network call per name. Fails open to every name None (sorted last)."""
    syms = [str(s) for s in (syms or [])]
    if caps_fn is None:
        from catalysts.promo_circuit import market_caps_for

        def caps_fn(names):
            return market_caps_for(names, {}, cap=0)
    try:
        got = caps_fn(list(syms)) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum tab: market-cap read failed: %s", exc)
        got = {}
    got = got if isinstance(got, dict) else {}
    return {s: _f(got.get(s)) for s in syms}


def cap_block(caps: dict, syms, sort: str) -> Optional[dict]:
    """The served 💰 line when a cap order is on (None otherwise): which way,
    and how many of the ordered leaders had no cached cap (they sit last)."""
    if sort not in CAP_SORTS:
        return None
    syms = list(syms or [])
    c = caps if isinstance(caps, dict) else {}
    none = sum(1 for s in syms if (_f(c.get(s)) or 0.0) <= 0)
    largest = sort == SORT_MARKET_CAP
    line = (f"\U0001F4B0 Ordered by market cap, {'largest' if largest else 'smallest'} "
            f"first — the weekly shares-cache cap; display only, it gates nothing. "
            f"{_n(none)} of {_n(len(syms))} leaders have no cached market cap — they sit "
            "last, in rank order.")
    return {"sort": sort, "largest_first": largest, "ordered": len(syms),
            "with_cap": len(syms) - none, "no_cap": none, "line": line}


def _pct(v) -> str:
    f = _f(v)
    return "—" if f is None else f"{f:+.1f}%"


def dm_stats(pick: dict) -> list:
    p = pick or {}
    rs = _f(p.get("rs_rank"))
    return [{"k": "12m", "v": _pct(p.get("return_12m"))},
            {"k": "6m", "v": _pct(p.get("return_6m"))},
            {"k": "3m", "v": _pct(p.get("return_3m"))},
            {"k": "1m", "v": _pct(p.get("return_1m"))},
            {"k": "RS", "v": "—" if rs is None else f"{rs:.0f}"}]


def zone_stats(zone: dict) -> list:
    """`Room` (plan) and `Band` (the floor fold). No `To band`: the distance
    lives once, on the PRICE-rung badge."""
    ok = (zone or {}).get("reason") == "ok"
    return [{"k": "Room", "v": (zone.get("room_stat") or "—") if ok else "—"},
            {"k": "Band", "v": f"floor {zone.get('floor') or FLOOR_UNKNOWN}" if ok else "—"}]


def zone_badge(zone: dict, dist_badge=None) -> dict:
    """With a band: the board's `_dist_badge` (passed in by the builder).
    Without: the honest NO_* text, muted."""
    z = zone or {}
    dem = z.get("demand")
    if z.get("reason") == "ok" and isinstance(dem, dict) and callable(dist_badge):
        return dist_badge(dem.get("distance_pct"), "the demand band")
    return {"text": _NO_TEXT.get(z.get("reason"), NO_BAND_TEXT), "tone": "muted"}


def why_text(pick: dict, zone: dict) -> str:
    p = pick or {}
    return (f"{RANK_CHIP_FMT.format(rank=p.get('rank'))} · 12m "
            f"{_pct(p.get('return_12m'))} · {zone_text(zone)}")


def why_text_v2(pick: dict, zone: dict) -> str:
    """v2: a ranked pick reads as v1; an unranked research name says so instead of a rank."""
    p = pick or {}
    if p.get("rank") is not None:
        return why_text(p, zone)
    return f"{RESEARCH_CHIP} · 12m {_pct(p.get('return_12m'))} · {zone_text(zone)}"


def rank_badge_v2(pick: dict) -> dict:
    """v2: the v1 rank chip for a ranked pick; a muted "research only" chip for an unranked research name."""
    p = pick or {}
    if p.get("rank") is not None:
        return {"text": RANK_CHIP_FMT.format(rank=p.get("rank")), "tone": "good"}
    return {"text": RESEARCH_CHIP, "tone": "muted"}


def regime_line_v2(regime) -> str:
    """v2: the engine's label, SPY over the real lookback and the Treasury bill over the SAME dates."""
    if not isinstance(regime, dict):
        return f"{MARK} regime unavailable"
    lab = regime.get("lookback_label") or ""
    spy = _f(regime.get("spy_return_gate"))
    bill = _f(regime.get("bill_return_gate"))
    spy_txt = SPY_MISSING if spy is None else f"{spy:+.2f}%"
    bill_txt = "not loaded" if bill is None else f"{bill:+.2f}%"
    return (f"{MARK} {regime.get('label') or ''} · SPY {lab} {spy_txt} · Treasury bill {bill_txt} over the same "
            "dates (the hurdle)")


def ndc_line(entry: Optional[dict]) -> Optional[str]:
    n = int((entry or {}).get("needs_deal_check_count") or 0)
    return NDC_LINE_FMT.format(n=_n(n)) if n > 0 else None


def regime_line(regime) -> str:
    if not isinstance(regime, dict):
        return f"{MARK} regime unavailable"
    spy = _f(regime.get("spy_return_12m"))
    spy_txt = SPY_MISSING if spy is None else f"{spy:+.2f}%"
    return f"{MARK} {regime.get('label') or ''} · SPY 12m {spy_txt} (the page's hurdle)"


def _n(x) -> str:
    try:
        return f"{int(x or 0):,}"
    except (TypeError, ValueError):
        return "0"


def _min_cap_txt() -> str:
    try:
        from supply_demand import zone_store
        return f"${float(zone_store.MIN_CAP_USD) / 1e6:,.0f}M"
    except Exception:                                           # noqa: BLE001
        return "the store's"


def _order_text(sort: str, themes_first: bool) -> str:
    order = ("" if sort != SORT_NEAREST_DEMAND else
             " — reordered \U0001F4CD nearest demand first (floor intact, then unknown, "
             "then swept, then broken; closest first; rank breaks ties)")
    if sort in CAP_SORTS:
        order = (" — reordered \U0001F4B0 by market cap, "
                 f"{'largest' if sort == SORT_MARKET_CAP else 'smallest'} first "
                 "(no cached cap last; rank breaks ties)")
    if themes_first:
        order += " — theme names lead (themes box)"
    return order


def _zone_counts_text(c: dict, e: dict) -> str:
    built = e.get("built_at") or "\u2014"
    return (f"{_n(c.get('with_band'))} sit above a demand band ({_n(c.get('held'))} with the "
            f"floor intact, {_n(c.get('swept'))} swept, {_n(c.get('broken'))} broken, "
            f"{_n(c.get('floor_unknown'))} unknown), {_n(c.get('no_band'))} have no demand band "
            f"under the price, {_n(c.get('no_doc'))} have no stored bands (the store covers "
            f"names at or above {_min_cap_txt()} cap), {_n(c.get('no_print'))} had no print. "
            f"{_n(c.get('dropped_thin'))} under the liquidity floor; showing "
            f"{_n(c.get('shown'))}. Ranked {built} from the "
            f"{_scan_txt(e.get('scan_generated_at'))} scan.")


def header_text(counts: dict, *, entry: dict, sort: str, themes_first: bool) -> str:
    c = counts or {}
    e = entry or {}
    order = _order_text(sort, themes_first)
    return (f"{MARK} Ranks 1–{_n(c.get('pool'))} of the {_n(e.get('eligible'))} names "
            f"with a positive 12-month return, in the Dual Momentum page's own order{order}. "
            f"{_zone_counts_text(c, e)}")


def header_text_v2(counts: dict, *, entry: dict, sort: str, themes_first: bool) -> str:
    """v2: what the pool is (ranked picks, or unranked research names), then v1's own zone sentence."""
    c = counts or {}
    e = entry or {}
    note = e.get("order_note") or ""
    if e.get("pool_kind") == POOL_PICKS:
        head = (f"{MARK} Ranks 1–{_n(c.get('pool'))} of the names that pass every Dual Momentum check "
                f"(above the Treasury bill, no pending deal, enough history and liquidity), in the page's own "
                f"order ({note})")
    else:
        head = (f"{MARK} {e.get('research_header') or ''}: {_n(c.get('pool'))} names pass every other check, shown "
                f"unranked in the page's order ({note}), never as picks")
    return f"{head}{_order_text(sort, themes_first)}. {_zone_counts_text(c, e)}"


def _scan_txt(v) -> str:
    f = _f(v)
    if f is not None and f > 1e9:
        return datetime.fromtimestamp(f, tz=ET).isoformat(timespec="minutes")
    return str(v) if v not in (None, "") else "—"


def _block(state: str, *, entry: Optional[dict], counts, sort, header: str,
           filters: Optional[dict] = None, cap_sort: Optional[dict] = None,
           next_in_line: Optional[dict] = None,
           surge_notes: Optional[dict] = None) -> dict:
    e = entry or {}
    if e.get("served_version") == V2:
        return dict(_block_v1(state, e, entry, counts, sort, header, filters, cap_sort, next_in_line, surge_notes),
                    regime_line=regime_line_v2(e.get("regime")),
                    served_version=V2, pool_kind=e.get("pool_kind"),
                    research_header=e.get("research_header"),
                    needs_deal_check_count=int(e.get("needs_deal_check_count") or 0),
                    needs_deal_check_line=ndc_line(e), status_counts=dict(e.get("status_counts") or {}),
                    order_note=e.get("order_note"), gate_label=e.get("gate_label"))
    return _block_v1(state, e, entry, counts, sort, header, filters, cap_sort, next_in_line, surge_notes)


def _block_v1(state, e, entry, counts, sort, header, filters, cap_sort, next_in_line, surge_notes) -> dict:
    return {"state": state, "regime": e.get("regime"),
            "regime_line": regime_line(e.get("regime")) if entry else None,
            "gate_lookback_days": e.get("gate_lookback_days"),
            "pool": len(e.get("picks") or []) if entry else None,
            "eligible": e.get("eligible"), "universe": e.get("universe_size"),
            "counts": dict(counts) if counts is not None else None,
            "sort": sort, "header": header, "note": NOTE,
            "built_at": e.get("built_at"),
            "scan_generated_at": e.get("scan_generated_at"),
            "page_route": PAGE_ROUTE, "measured": MEASURED, "filters": filters,
            "cap_sort": cap_sort, "next_in_line": next_in_line,
            "surge_notes": surge_notes}


def ready_block(counts: dict, *, entry: dict, sort: str, themes_first: bool,
                filters: Optional[dict] = None, cap_sort: Optional[dict] = None,
                next_in_line: Optional[dict] = None,
                surge_notes: Optional[dict] = None) -> dict:
    head = header_text_v2 if (entry or {}).get("served_version") == V2 else header_text
    return _block("ready", entry=entry, counts=counts, sort=sort,
                  header=head(counts, entry=entry, sort=sort,
                              themes_first=themes_first), filters=filters,
                  cap_sort=cap_sort, next_in_line=next_in_line,
                  surge_notes=surge_notes)


def warming_block() -> dict:
    return _block("warming", entry=None, counts=None, sort=None, header=WARMING_NOTE)


def no_scan_block() -> dict:
    return _block("no_scan", entry=None, counts=None, sort=None, header=NO_SCAN_NOTE)


def error_note(reason) -> str:
    return ERROR_NOTE_FMT.format(reason=str(reason or "unknown"),
                                 mins=int(FAIL_RETRY_SEC // 60))


def error_block(reason) -> dict:
    return _block("error", entry=None, counts=None, sort=None, header=error_note(reason))


# ---------------------------------------------------------------------------
# 🌀 / 📍 / 🔑 filters (Ajay 2026-09-29): views over existing reads, gate nothing
# ---------------------------------------------------------------------------
FILTER_PARAM = "dm"
FILTER_KEYS = ("amd", "zone", "level")             # canonical order; FE DM_FILTER_KEYS pinned equal
FILTER_LABELS = {"amd": "\U0001F300 AMD raided",
                 "zone": "\U0001F4CD Near demand zone",
                 "level": "\U0001F511 Near a lower key level"}
AMD_RAIDED = TB.AMD_TURNING                         # the AMD Raided tab's own state — never the literal
# HIS CALL (spec §7 #1): no existing "near a key level" constant (PIERCE_PCT is the
# break buffer, AT_LEVEL_PCT the "at the level" band). A display cut-off, NOT a rule.
KEY_LEVEL_NEAR_PCT = 1.0
LEVEL_STATUSES = ("ranked", "broken", "no_level", "stale", "no_print")   # ⊂ KLT.COUNT_KEYS (test-pinned)
LEVEL_UNREAD = "unread"
FILTERS_NOTE = ("Ticked boxes narrow the leaders — every ticked box must pass. They sort "
                "nothing, push nothing, gate nothing and enter no lane.")
FILTER_EMPTY_FMT = (MARK + " No leader in ranks 1–{pool} passes every ticked box ({labels}) — "
                    "untick one to see more; the line above says how many each box hid.")
# HOW the ticked boxes combine (Ajay 2026-09-29, after 🌀 5 · 📍 12 · 🔑 2 showed
# 0 names together: "How can I see all of these? at the same time? is there a
# check box selection?"). ANY (the default) = a leader passing ANY ticked box
# shows, with a served badge for each ticked box it passes; ALL = the "must
# match all" switch, every ticked box must pass. `?dm_mode=all`; absent or
# unknown = any. Not-read never passes a box in either mode.
FILTER_MODE_PARAM = "dm_mode"
MODE_ANY = "any"
MODE_ALL = "all"
FILTER_MODES = (MODE_ANY, MODE_ALL)
FILTER_MODE_DEFAULT = MODE_ANY
MODE_ALL_LABEL = "must match all"
FILTERS_NOTE_ANY = ("Ticked boxes narrow the leaders — a leader passing ANY ticked box shows, "
                    "with a badge for each ticked box it passes; tick \u201cmust match all\u201d "
                    "to need every one. They sort nothing, push nothing, gate nothing and "
                    "enter no lane.")
FILTER_EMPTY_ANY_FMT = (MARK + " No leader in ranks 1–{pool} passes any ticked box ({labels}) — "
                        "tick another box to see more; the line above says how many each "
                        "box passed.")


def near_demand_pct() -> float:
    """The 🎯 gate's own proximity bound: the default `demand_proximity_gate`
    binds (the 🎯 read calls it without overriding it), read off its signature
    — the `_engine_min_rs` pattern — so this module never spells or retypes
    the alert constant."""
    return float(inspect.signature(AG.demand_proximity_gate)
                 .parameters["max_above_pct"].default)


def parse_filters(spec) -> tuple:
    """`"level,AMD, foo"` -> ("amd", "level"). Unknown tokens are dropped (never
    an error); None / non-str / blank -> (). Canonical FILTER_KEYS order."""
    if not isinstance(spec, str) or not spec.strip():
        return ()
    toks = {t.strip().lower() for t in spec.replace("+", ",").split(",")}
    return tuple(k for k in FILTER_KEYS if k in toks)


def amd_reads(syms, *, doc=None, now=None) -> tuple:
    """({SYM: cell}, summary) — ONE `hottest_amd.attach` over a one-roster
    body (the AMD Raided tab's stored sweep, rename-aware, 5-min cached).
    `attach` never raises: store down -> every cell blank("store_unavailable")."""
    from rotation import hottest_amd as HA
    rows = [{"symbol": s} for s in syms]
    summary = HA.attach({"themes": [{"names": rows}]}, doc=doc, now=now)
    return {r["symbol"]: r.get(HA.ROW_KEY) for r in rows}, (summary or {})


def _kl_pool_entry(syms, *, now, universe, build_fn):
    """The Key Levels tab's own `build` over the pool, MEMOISED (critic fix 2,
    2026-09-29): the per-box counts are served on every ready request, ticked
    or not, and the build is a closed-bar read that cannot change inside one
    (session, scan generation, pool). Key = (session ISO, `scan_generation()`,
    tuple(syms)); freshness = the Key Levels tab's own `KLT.MEMO_TTL_SEC`
    (cache freshness, NOT a rule). ONE newest entry. A raising build is never
    memoised (the caller turns it into LEVEL_UNREAD). The live-print `rank`
    is NOT memoised — it runs on every request against this request's
    snapshot."""
    from chart_maps import key_levels_tab as KLT
    session = KLT.session_for(now)
    key = (session.isoformat(), scan_generation(), tuple(syms), str(universe))
    with _lock:
        held_key, held, ts = _kl_memo.get("key"), _kl_memo.get("entry"), _kl_memo.get("ts")
    if (held is not None and held_key == key
            and (time.time() - float(ts or 0)) < KLT.MEMO_TTL_SEC):
        return held
    entry = (build_fn or KLT.build)(universe, session, universe_fn=lambda _u: list(syms))
    with _lock:
        _kl_memo.clear()
        _kl_memo.update(key=key, entry=entry, ts=time.time())
    return entry


def key_level_reads(syms, raw, *, now, first_seen, universe="full", build_fn=None) -> tuple:
    """({SYM: {"status", "near"}}, error-or-None) — the Key Levels tab's own
    `build` over the pool (memoised, `_kl_pool_entry`) + its own per-name
    `rank` outcome. Never mutates the entry; a failed build -> every name
    LEVEL_UNREAD and the reason."""
    from chart_maps import key_levels_tab as KLT
    syms = [str(s) for s in (syms or [])]
    try:
        entry = _kl_pool_entry(syms, now=now, universe=universe, build_fn=build_fn)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dual momentum tab: key-level read failed: %s", exc)
        return {s: {"status": LEVEL_UNREAD, "near": None} for s in syms}, (str(exc)[:200] or "unknown")
    out = {}
    for s in syms:
        ranked, counts = KLT.rank({**entry, "syms": [s]}, raw, now=now, first_seen=first_seen or {})
        st = next((k for k in LEVEL_STATUSES if counts.get(k)), LEVEL_UNREAD)
        # a COPY: the entry is memoised, the tile's block must never alias it
        out[s] = {"status": st, "near": copy.deepcopy(ranked[0]["near"]) if ranked else None}
    return out, None


def tile_filter(amd_cell, zone, level_read) -> dict:
    """One leader's three reads — PURE. True passes, False fails, None = not
    read (a ticked box hides a None; it never passes)."""
    cell = amd_cell if isinstance(amd_cell, dict) else None
    if cell is not None and cell.get("known") is True:
        amd = cell.get("grade") == AMD_RAIDED
        amd_grade, amd_reason = cell.get("grade"), None
    else:
        amd, amd_grade = None, None
        amd_reason = cell.get("reason") if cell is not None else None
    gate = (zone or {}).get("gate") if isinstance(zone, dict) else None
    prox = gate.get("prox_ok") if isinstance(gate, dict) else None
    if isinstance(zone, dict) and zone.get("reason") == "no_band":
        # A stored doc was read against a real print and no demand band sits
        # under it: that IS the read, and it is not near demand — a plain
        # FAIL, never "not read" (critic fix 3, 2026-09-29).
        zone_ok = False
    else:
        zone_ok = prox if isinstance(prox, bool) else None
    lr = level_read if isinstance(level_read, dict) else {}
    status = lr.get("status") if lr.get("status") in LEVEL_STATUSES else LEVEL_UNREAD
    near = lr.get("near") if isinstance(lr.get("near"), dict) else None
    level = None
    if status == "ranked":
        d = _f((near or {}).get("distance_pct"))
        level = None if d is None else abs(d) <= KEY_LEVEL_NEAR_PCT
    elif status in ("broken", "no_level"):
        level = False
    return {"amd": amd, "amd_grade": amd_grade, "amd_reason": amd_reason,
            "zone": zone_ok, "level": level, "level_status": status,
            "level_near": near if status == "ranked" else None}


def parse_mode(v) -> str:
    """`?dm_mode=` -> MODE_ALL only for "all" (any case / spacing); absent,
    blank, junk or a non-str -> MODE_ANY (the default)."""
    return MODE_ALL if isinstance(v, str) and v.strip().lower() == MODE_ALL else MODE_ANY


def passes(tf, active, mode=FILTER_MODE_DEFAULT) -> bool:
    """ANY (default): at least one ticked box is True. ALL: every ticked box is
    True. None (not read) never passes a box; no ticked box -> True."""
    tf = tf if isinstance(tf, dict) else {}
    act = tuple(active or ())
    if not act:
        return True
    hits = [tf.get(k) is True for k in act]
    return all(hits) if parse_mode(mode) == MODE_ALL else any(hits)


def filter_badges(tf, active) -> list:
    """The served badge for EACH TICKED box this leader passes (True only —
    never a fail, never a not-read), in FILTER_KEYS order; [] with nothing
    ticked. Text = the box's own label, so the card reads which box let the
    leader in. Built from the tile's `dm_filter` read — the page computes none."""
    tf = tf if isinstance(tf, dict) else {}
    act = set(active or ())
    return [{"text": FILTER_LABELS[k], "tone": "good", "dm_filter": k}
            for k in FILTER_KEYS if k in act and tf.get(k) is True]


def _measured_clause() -> str:
    from rotation import hottest_amd as HA
    M = HA.AMD_MEASURED
    return f"MEASURED INVERTED on its own claim ({M['date']}): {M['claim']} — a narrowing, not a pick."


def amd_note(summary) -> str:
    s = summary if isinstance(summary, dict) else {}
    if not s.get("available"):
        return ("\U0001F300 The nightly AMD sweep could not be read, so no leader has an AMD "
                "state right now — ticked, this box passes no leader. " + _measured_clause())
    stamp = str(s.get("built_at_et") or "")[:16].replace("T", " ") or "time unknown"
    txt = (f"\U0001F300 The AMD Raided tab's own state, from the nightly sweep ({stamp} ET). "
           + _measured_clause())
    if s.get("stale") and s.get("stale_note"):
        txt += " " + str(s["stale_note"])
    return txt


def zone_note() -> str:
    return (f"\U0001F4CD In the demand band or at most {near_demand_pct():g}% above its top — "
            "the \U0001F3AF gate's own proximity read, the same number the phone alerts use. "
            "UNMEASURED on these leaders.")


def level_note(error=None) -> str:
    from chart_maps import key_levels_tab as KLT
    txt = (f"\U0001F511 The Key Levels tab's nearest {KLT.LOWS} not yet broken, at most "
           f"{KEY_LEVEL_NEAR_PCT:g}% from the print — a display cut-off awaiting your call. "
           "UNMEASURED.")
    if error:
        txt += (f" The key-level read failed this time ({error}); ticked, this box passes "
                "no leader.")
    return txt


def filter_line(items, passed_all, pool, *, mode=MODE_ALL, shown=None) -> Optional[str]:
    """The served line for the ticked boxes. ALL: each box's pass / hidden
    (what that box hid) and how many pass every box. ANY: each box's pass
    count, then how many pass at least one and how many are hidden (they pass
    none — a not-read counts as not passing)."""
    on = [i for i in (items or []) if isinstance(i, dict) and i.get("on")]
    if not on:
        return None
    if parse_mode(mode) == MODE_ANY:
        bits = []
        for i in on:
            b = f"{i['label']}: {_n(i.get('pass'))} pass"
            if int(i.get("no_read") or 0) > 0:
                b += f" ({_n(i.get('no_read'))} not read)"
            bits.append(b)
        n_shown = int(shown or 0)
        n_pool = int(pool or 0)
        return (f"Filters on (any ticked box) — {'; '.join(bits)}. {_n(n_shown)} of {_n(n_pool)} "
                f"pass at least one ticked box, {_n(max(n_pool - n_shown, 0))} hidden (they pass "
                "none of them; a leader passing several shows once, with a badge for each).")
    bits = []
    for i in on:
        b = f"{i['label']}: {_n(i.get('pass'))} pass, {_n(i.get('hidden'))} hidden"
        if int(i.get("no_read") or 0) > 0:
            b += f" ({_n(i.get('no_read'))} not read)"
        bits.append(b)
    return (f"Filters on ({MODE_ALL_LABEL}) — {'; '.join(bits)}. {_n(passed_all)} of {_n(pool)} "
            f"pass every ticked box (each count is over all {_n(pool)} ranked leaders; a name "
            "can fail more than one).")


def filter_empty_note(active, pool, mode=FILTER_MODE_DEFAULT) -> str:
    labs = [FILTER_LABELS[k] for k in active if k in FILTER_LABELS]
    if parse_mode(mode) == MODE_ALL:
        return FILTER_EMPTY_FMT.format(pool=_n(pool), labels=" + ".join(labs))
    return FILTER_EMPTY_ANY_FMT.format(pool=_n(pool), labels=" or ".join(labs))


def filters_block(tfs, active, *, pool, amd_summary, level_error,
                  mode=FILTER_MODE_DEFAULT) -> dict:
    """Per-box counts over EVERY pool tile, each box independently (computed
    whether or not it is ticked), plus the served line when any is ticked.

    `mode` (ANY default / ALL) decides `shown` = how many leaders the ticked
    boxes let through (`passed_any` / `passed_all`) and `hidden` = pool - shown
    (in ANY: the leaders passing NONE of the ticked boxes). An item's own
    `hidden` stays what that box ON ITS OWN hides (fail + not read) — the ALL
    line's per-box number; the ANY line prints only each box's pass count."""
    tfs = [t if isinstance(t, dict) else {} for t in (tfs or [])]
    act = tuple(k for k in FILTER_KEYS if k in (active or ()))
    md = parse_mode(mode)
    notes = {"amd": amd_note(amd_summary), "zone": zone_note(),
             "level": level_note(level_error)}
    items = []
    for k in FILTER_KEYS:
        vals = [t.get(k) for t in tfs]
        n_pass = sum(1 for v in vals if v is True)
        n_fail = sum(1 for v in vals if v is False)
        n_none = len(vals) - n_pass - n_fail
        on = k in act
        items.append({"key": k, "label": FILTER_LABELS[k], "on": on, "pass": n_pass,
                      "fail": n_fail, "no_read": n_none,
                      "hidden": (n_fail + n_none) if on else 0, "note": notes[k]})
    passed_all = sum(1 for t in tfs if passes(t, act, MODE_ALL)) if act else None
    passed_any = sum(1 for t in tfs if passes(t, act, MODE_ANY)) if act else None
    shown = (passed_all if md == MODE_ALL else passed_any) if act else None
    return {"keys": list(FILTER_KEYS), "active": list(act), "pool": int(pool or 0),
            "mode": md, "mode_param": FILTER_MODE_PARAM, "mode_all_label": MODE_ALL_LABEL,
            "passed_all": passed_all, "passed_any": passed_any, "shown": shown,
            "hidden": (len(tfs) - shown) if act else 0, "items": items,
            "line": filter_line(items, passed_all, pool, mode=md, shown=shown) if act else None,
            "note": (FILTERS_NOTE if md == MODE_ALL else FILTERS_NOTE_ANY),
            "near_demand_pct": near_demand_pct(),
            "near_level_pct": KEY_LEVEL_NEAR_PCT, "measured": False}
