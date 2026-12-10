"""The 5-minute Gajjala pass — `python -m market_hours.gate chart_maps.gajjala.run` (BUILD_SPEC §3.10 / WP4, 2026-10-13).

ONE pass, every 5 minutes 04:01–20:01 ET on trading days (minute 1, so the bucket that closed at :00 / :05 has settled):
  window → lease → ONE whole-market Massive snapshot → his scanner (scanner.scan_rows) → split hold-out for the names new
  this session → `gajjala_scan` → after-hours: the ☀️ carry set REPLACED (only on a good snapshot) → today's halts into
  the ledger → the listed set (today + STAY_LISTED_SESSIONS carry) → float chain steps 1–2 (cache, Massive) → 🎾 squeeze
  history for new names (bounded) → closed 5/15-minute frames (budgeted) → the five detectors → the paced Yahoo float
  refinement (🎾-alive names first) and a 🎾 re-read for every float that changed → ☀️ premarket levels / 🌙 K10 confirm
  (rotation) → `gajjala_reads` → the push gate (alerts.run_pass: LIVE since 2026-10-16 — Ajay's call; GAJJALA_PUSH_MODE) → 🧠 potentials
  (potential.run_pass: the tracker + the LIVE gajjala_potential push) → the pass doc + the /alerts rows
  (supply_demand.alert_status, kinds gajjala_setup and gajjala_potential) → lease released.

🧠 2026-10-15 (Ajay: "Give me an alert all continous tracker on these specifically when I get alert I will jump on to
ride the wave"). The potential gate rides THIS pass — no crontab line of its own (a deploy never ships the crontab). The
A+ gate and the potential gate each run in their own try (AMENDMENTS4 D1): one raising never silences the other, and
each /alerts row carries its own reason. The pass runs 04:01–20:01; the potential window is 04:00–20:00 ET with
09:30–09:45 muted (potential.window_reason) — so the ringing passes are 04:01 … 19:56 minus the three muted ones.

The module refuses to run outside PASS_OPEN_ET–PASS_CLOSE_ET on a market day (exit 0, no snapshot call): the crontab hour
field 4-20 also fires 20:06–20:56, and those ticks must do nothing.

`--dry-run` (an agent's probe from a THROWAWAY container): every writer is a recorder — the store's collections are read
through and every write is captured, the sender and the /alerts row are recorders, the minute loader fetches without the
1-minute cache write, the float chain reads the cache and Massive only (no Yahoo, no 429 marker). Nothing reaches Mongo or
a phone. `--json` prints the pass summary; `--now ISO` replays a clock (a naive stamp is ET, the house rule);
`--symbols A,B` narrows the names read (in a dry run they are read even when not listed — a hand check).
AMENDMENTS10 F7 (2026-10-16, the A+ kind is LIVE): a `--now` replay without `--dry-run` refuses (one log line, exit 2) —
a replayed clock on the real store would ring the real sender. The cron line never passes `--now`; an `--on-demand`
pass runs both push gates dry whatever the clock (K2), so it is not refused.

🔄 2026-10-15 — the on-open pass (Ajay: "When ever I open Gajjala's intiate a new scan of stocks.  In that moment and if
there are any enterable stocks on the top which I see in potential i guess"; DECISIONS5 K2/K4, C1–C7, AMENDMENTS5).
`--on-demand` runs `run_on_demand` = run_pass(on_demand=True): the api spawns it as a SUBPROCESS (A1 — never a thread in
the api; this module is the cron's own entry). The real store, the short bar budget ON_DEMAND_BUDGET_SEC, no Yahoo
float refinement, BOTH push gates dry — an open never rings a device, claims nothing, writes no tracker doc and no
/alerts row (K2) — and its own pass doc `"{date}|{HH:MM:SS}|open"` (`on_demand: True`) that moves "latest" (never
backwards, never when it re-read no name — A13) and never "latest_cron" (A10). The lease is split (store.py): the cron
min gap counts cron starts only, stamped with the TICK clock (A6); an on-open claim needs only "not held"; a cron tick
that finds an on-open pass holding the lease waits (ON_DEMAND_POLL_SEC polls, at most CRON_WAIT_ON_DEMAND_SEC) and then
takes it over — an open never makes a cron tick skip or refuse (C1). A taken-over on-open pass checks its token before
every write of its tail and stops writing (status "superseded", exit 0 — A8). Closed bars only: an open between two
passes reads the same closed bars; it adds the fresh snapshot (new scanner names), never a newer bar (C3).

🧪 2026-11-01 — the audit overlay (Ajay "create a new tab for Gajjals when you modifiy with audit of End of day..
Gajjals-Audited"): after the pass summary and before the 🧠 gate, `audited_pass.run_step` reads THIS pass's reads, in its
own fence, and writes ONLY the gajjala_audited_* collections (SHADOW, never sent; never a key of the summary, never an
`errors` entry — a failure is logged).

⏱ 2026-11-09 — bar close + settle (GG LIVE spec §3.4; Ajay "make it more live with websockets or something else where
there is a low latency monitoring on the prices action changes"): the cron path also spawns ONE detached
`--at-bar-close` child (bar_close.py). Shipped in `probe` mode (GAJJALA_BAR_CLOSE_MODE, HIS CALL #5): it measures whether
the bar is final at close + BAR_SETTLE_SEC and writes gajjala_bar_final only — the pass timing (`:x1`) does not change.

Every dependency is injected (`Deps`), so the tests run the real scanner, bars and detectors on fixture rows. UNMEASURED:
nothing here trades, sizes or enters a lane.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime, time as dtime, timedelta, timezone
from types import SimpleNamespace
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from . import constants as GC

log = logging.getLogger("chart_maps.gajjala.run")

ET = ZoneInfo("America/New_York")


# ── the clock ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _utc(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)


def _upto(raw, now):
    """Formulas audit D13 (2026-11-11): the 1-minute frame cut at the pass clock — minutes whose bucket START is before
    `now` (naive UTC index, daytrading.data). A replay (--now): no later bar leaks into ☀️ / 🌙. A live pass hands
    `now=None` (run_pass: `cut`) and gets the SAME frame back — a minute that printed while the pass ran is kept.

    None / empty → returned as is; nothing at or after `now` → the SAME frame (not a copy).
    `now` is read by `_utc` (this module's clock); an index that carries a tz is compared tz-aware."""
    if now is None or raw is None or getattr(raw, "empty", True):
        return raw
    cut = _utc(now)
    if getattr(raw.index, "tz", None) is None:
        cut = cut.replace(tzinfo=None)
    keep = raw.index < cut
    return raw if keep.all() else raw[keep]


def _carried_adds(st, session, names, rows) -> set:
    """⛔🔒 2026-11-25 review (fail-open) — on an unreadable scan window: the listed names with NO row this pass whose
    stored read doc is a ⛔🔒 add (si_ssr_names.is_add — the read doc's ctx tag flag). A row of this pass decides
    (added_symbols). An unreadable read doc is no proof either way: it reads as not-an-add (store._find_one's None —
    GG's own carried names are never held by a fault)."""
    from . import si_ssr_names as SSN                           # run_pass's own local-import convention
    have = {str(r["symbol"]).upper() for r in rows or () if isinstance(r, dict) and r.get("symbol")}
    out = set()
    for s in names or ():
        if s in have:
            continue
        try:
            if SSN.is_add(st.get_read(session, s)):
                out.add(s)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: si/ssr carried add unreadable for %s: %s", s, type(exc).__name__)
    return out


def _run_bases_of(frames: dict, who: str) -> dict:
    """📶 2026-11-15 (Ajay "There is a concept of 3 bases and climax run can you bake that in to the app please") —
    {SYM: run_bases.count block} over each name's counting frame (GC.RUN_BASE_FRAME), one try per name: a failing
    name has no key (logged ONCE per pass) and the pass never breaks. Information only — stored on the read doc, never
    in ctx / alert_ctx, never a gate."""
    out: dict = {}
    try:
        from . import run_bases as RB
    except Exception as exc:                                    # noqa: BLE001
        log.warning("%s: run_bases unavailable: %s", who, type(exc).__name__)
        return out
    logged = False
    for s, fr in (frames or {}).items():
        try:
            blk = RB.count(RB.frame_of(fr))
        except Exception as exc:                                # noqa: BLE001
            if not logged:
                log.warning("%s: base count failed for %s: %s", who, s, type(exc).__name__)
                logged = True
            continue
        if isinstance(blk, dict):
            out[s] = blk
    return out


def _gg_like_of(rdoc: dict, sym: str, logged: Optional[dict] = None) -> dict:
    """🧘 2026-11-27 (Ajay "find calmer and better setups.. I want to make sure we are finding similar setups to
    Gajjala") — {setup: gg_like block} of ONE read doc about to be stored (gg_like.doc_blocks over its own stored frame
    tile), {} on any fault (logged ONCE per `logged` dict — once per pass). Display only: stored on the read doc and
    frozen on a ring, never in ctx / alert_ctx / pot_ctx, never a gate, a sort or a count. Observed on GG's example
    charts, not his rule; UNMEASURED."""
    try:
        from chart_maps.gajjala import gg_like as GL
        out = GL.doc_blocks(rdoc)
        return out if isinstance(out, dict) else {}
    except Exception as exc:                                    # noqa: BLE001
        if logged is None or not logged.get("done"):
            log.warning("gajjala pass: gg like check failed for %s: %s", sym, type(exc).__name__)
            if logged is not None:
                logged["done"] = True
        return {}


def _pb_lines_into(rdoc: dict, fr, sym: str, logged: Optional[dict] = None) -> None:
    """📍 2026-12-02 (Ajay: "Watch, ⤢ and 🚩 cards") — sets rdoc[PBL.TILE_KEY] to the name's pullback-lines block over its
    own 5-min frame through gajjala_watch.pb_lines (the Watch's ONE engine); no key when off / nothing to draw / any
    fault (logged ONCE per `logged` dict). Display only: stored on the read doc, never in ctx / alert_ctx / pot_ctx,
    never a gate, a sort or a count. UNMEASURED."""
    try:
        from chart_maps.gajjala_watch import pb_lines as PBL
        if not PBL.ON:
            return
        blk = PBL.tile_block(fr)
        if isinstance(blk, dict):
            rdoc[PBL.TILE_KEY] = blk
    except Exception as exc:                                    # noqa: BLE001
        if logged is None or not logged.get("done"):
            log.warning("gajjala pass: pullback lines failed for %s: %s", sym, type(exc).__name__)
            if logged is not None:
                logged["done"] = True


def in_window(now: datetime) -> bool:
    """PASS_OPEN_ET ≤ now ≤ PASS_CLOSE_ET (ET) on a market day (the house calendar)."""
    from catalysts.medical.reaction import is_market_day
    et = _utc(now).astimezone(ET)
    t = et.time().replace(second=0, microsecond=0)
    return (is_market_day(et.date()) and dtime.fromisoformat(GC.PASS_OPEN_ET) <= t
            <= dtime.fromisoformat(GC.PASS_CLOSE_ET))


# ── dependencies (real by default; the tests and --dry-run replace them) ──────────────────────────────────────────
def _snapshot():
    from sepa import prices
    return prices.market_snapshot_with_meta(include_otc=GC.SCAN_INCLUDE_OTC)


def _load_day(sym, day, force=False, include_premarket=True, include_afterhours=False):
    from daytrading.data import load_intraday
    return load_intraday(sym, day, force=force, include_premarket=include_premarket,
                         include_afterhours=include_afterhours)


def _dry_load_day(sym, day, force=False, include_premarket=True, include_afterhours=False):
    """The minute loader WITHOUT the cache write (`_mongo_put_day` never runs) — a dry run writes nothing."""
    from daytrading.data import _fetch_massive_minute, _filter_sessions
    df = _fetch_massive_minute(sym, day, day)
    if df is None or df.empty:
        return None
    return _filter_sessions(df, include_premarket, include_afterhours)


def _read_all(frames, ctx):
    from . import detectors
    return detectors.read_all(frames, ctx)


def _halts():
    from catalysts.halts import get_today_halts
    return get_today_halts()


def _dry_status_lookup(sym, *, fetch=True):
    """The cache read only — never a Yahoo call, never a 429 marker write."""
    from sepa.volume_movers import shares_status
    return shares_status(sym, fetch=False)


def _record_status(counts: dict, now: datetime, reason: Optional[str] = None) -> bool:
    from supply_demand import alert_status as AS
    return AS.record_pass(AS.GAJJALA_KIND, counts, now, reason=reason)


def _record_potential_status(counts: dict, now: datetime, reason: Optional[str] = None) -> bool:
    """The 🧠 /alerts row — its kind string from constants (no dependency on alert_status's own constant)."""
    from supply_demand import alert_status as AS
    return AS.record_pass(GC.POTENTIAL_PUSH_KIND, counts, now, reason=reason)


def _record_audited_status(counts: dict, now: datetime, reason: Optional[str] = None) -> bool:
    """🧪 2026-11-01 — the audit overlay's /alerts PASS-HEALTH row (not a push kind: nothing is ever sent)."""
    from supply_demand import alert_status as AS
    return AS.record_pass(AS.GAJJALA_AUDITED_KIND, counts, now, reason=reason)


def _record_high_si_status(counts: dict, now: datetime, reason: Optional[str] = None) -> bool:
    """🩳 2026-11-23 — the High SI cross push's /alerts row (its kind string from constants)."""
    from supply_demand import alert_status as AS
    return AS.record_pass(GC.HIGH_SI_CROSS_PUSH_KIND, counts, now, reason=reason)


@dataclass
class Deps:
    snapshot: Callable = _snapshot                 # () -> (rows, meta)
    load_day: Callable = _load_day                 # (sym, day, force=, include_premarket=, include_afterhours=) -> df
    read_all: Callable = _read_all                 # (frames {"5m","15m"}, ctx) -> {setup: Read}
    halts: Callable = _halts                       # () -> catalysts.halts payload
    status_lookup: Optional[Callable] = None       # float chain step 1 (None = context's default)
    massive_lookup: Optional[Callable] = None      # float chain step 2
    fetch_splits: Optional[Callable] = None        # scanner.hold_out_splits (None = drop10_tab.fetch_splits_strict)
    fetch_types: Optional[Callable] = None         # scanner.ensure_type_map (None = scanner.fetch_type_map)
    daily_loader: Optional[Callable] = None        # 🎾 history (None = prices.closed_daily_frame)
    send: Optional[Callable] = None                # (owner, payload) -> result (None = push.hooks.notify_gajjala_setup)
    owner: Optional[str] = None                    # None = portfolio.alerts._resolve_owner() at send time
    record_status: Callable = _record_status       # (counts, now, reason) -> bool — the /alerts row
    send_potential: Optional[Callable] = None      # 🧠 (owner, payload) -> result (None = push.hooks.notify_gajjala_potential)
    record_potential_status: Callable = _record_potential_status   # 🧠 (counts, now, reason) -> bool — its /alerts row
    sleep: Callable = time.sleep
    refine_floats: bool = True                     # the Yahoo step (off in a dry run)
    clock: Callable = time.monotonic               # the budget clock
    # 📌 2026-10-27 (Ajay "Add them to Gajjals, they are pretty good"; BUILD_SPEC26 §3.3): a flagged trader's stored
    # posts (None = trader_names.default_posts) and the in-pass re-read (None = NO in-pass refresh — tests, replays,
    # dry runs, the on-open pass; the cron path of main() passes trader_names.default_fetch)
    trader_posts: Optional[Callable] = None
    trader_fetch: Optional[Callable] = None
    # 🎪 2026-10-29 (Ajay "should we pull stocks from PROMO circuit by default every day"; BUILD_SPEC32 D3): the stored
    # Promo-circuit tags reader `(now) -> [tag doc]` (None = the step does not run and the pass doc gains NO key — tests,
    # replays, dry runs; the cron and on-open paths of main() pass promo_names.default_tags)
    promo_tags: Optional[Callable] = None
    # 🧪 2026-11-01 (the audit overlay, audited_pass.py): `(st) -> GGA store | None` (None = audited_pass.store_for's
    # default — the real default store → for_variant(GGA), a dry store → a dry GGA store, any other store → skipped),
    # and the overlay's /alerts pass-health row
    audited_store: Optional[Callable] = None
    record_audited_status: Callable = _record_audited_status
    # 🌫️ 2026-11-15 (Ajay "yes" to the day read): (st, now, session) -> doc | None. None = the step does not run and
    # nothing is written — tests, replays, dry runs; the cron and on-open paths of main() pass day_read.run_step. Never
    # a key of out, never read by any gate.
    day_read: Optional[Callable] = None
    # 🔀 2026-11-15 (Ajay "can you add an alert in horizonal fade when that happens?"): the ➖ Fade 9 / 21 EMA cross push,
    # alerts.run_fade_cross's signature. None = the step does not run (tests, replays, dry runs, the on-open pass); the
    # cron path of main() and the ⏱ bar-close child pass alerts.run_fade_cross. Never a key of out, never a gate.
    fade_cross: Optional[Callable] = None
    # 🧨 2026-11-18 (Ajay "yes should do a track recird fir the divergence aftger EMA 9 Cross over bullish"): the
    # divergence record, divergence.run_step's signature (st, frames, now, session) -> dict. None = the step does not run
    # (tests, replays, dry runs, the open); the cron path passes divergence.run_step. Never a key of out, never a gate.
    divergence: Optional[Callable] = None
    # 🩳 2026-11-23 (Ajay "And also add alerts for these talks when they are crossing EMA, 9 EMA over 21 EMA."): the 🩳
    # High SI sub's 9 / 21 EMA cross push, high_si_cross.run_step's signature, and its /alerts row writer. None = the
    # step does not run and nothing is written (tests, replays, dry runs, the on-open pass); the cron path passes both.
    # Never a key of out, never out["errors"], never a gate. Built OFF (GC.HIGH_SI_CROSS_PUSH_MODE).
    high_si_cross: Optional[Callable] = None
    record_high_si_status: Optional[Callable] = None
    # ⛔ 2026-11-23 (Ajay "No shorting at the bid (SEC short-sale restriction) Can we check or this for other stocks
    # too?"): the SSR read, the ⛔ engine's `record_pass` signature (rows, frames, now, session, *, followed=,
    # good=) -> dict. None = the step does not run (tests, replays, dry runs, the open); the cron path passes it. Never
    # a key of out, never a gate.
    ssr: Optional[Callable] = None
    # 💧 2026-11-24 (Ajay "Can you send me notification of volume dried please.."): the "Armed, volume dried" push +
    # forward tracker, vol_dried.run_step's signature (st, reads, frames, now, session, *, volume, ctx, owner). None =
    # the step does not run and nothing is written (tests, replays, dry runs, the on-open pass); the cron path passes
    # it. Runs right after the 🧠 step with the SAME `now` (its transition is the 🧠 tracker's stamp of THIS pass), and
    # only when the 🧠 gate completed. Never a key of out, never out["errors"], never a gate.
    vol_dried: Optional[Callable] = None
    # ⛔🔒🩳 2026-11-24 (Ajay "Days past little bit like AKAN is what I am mainly looking for many were so confident on
    # SSR.."; SPEC sissr §3.4): the stored SI / SSR / Reg SHO tags reader `(now, session) -> read`
    # (si_ssr_names.default_reader). None = the step does not run, the pass doc gains NO key and every read doc is byte-
    # identical (tests, replays, dry runs); the cron path passes it. An ADDED name is read but handed to NO push engine (C1).
    si_ssr_names: Optional[Callable] = None
    # 🩳 2026-11-27 (Ajay "Anytime something is in our Gajjalas we need to initiate a flow checking these values"; SPEC
    # sicheck §3.5): the on-entry SI source check queue,
    # `(names, session_iso) -> dict` (_si_entry → the entry check's enqueue, imported lazily). None = the step
    # does not run (tests, replays, dry runs, the on-open pass); the cron path passes _si_entry. Never a key of out, never
    # out["errors"], never a gate.
    si_entry: Optional[Callable] = None


# ── the dry-run store: read through, record every write ──────────────────────────────────────────────────────────
class _RecordingColl:
    """A collection that reads through to the real one (or reads nothing) and RECORDS every write instead of making it."""
    _WRITES = ("update_one", "update_many", "replace_one", "insert_one", "insert_many", "delete_one", "delete_many",
               "find_one_and_update", "create_index", "bulk_write")

    def __init__(self, name: str, real, log_: list):
        self._name, self._real, self._log = name, real, log_

    def find(self, *a, **k):
        return list(self._real.find(*a, **k)) if self._real is not None else []

    def find_one(self, *a, **k):
        return self._real.find_one(*a, **k) if self._real is not None else None

    def distinct(self, *a, **k):
        return self._real.distinct(*a, **k) if self._real is not None else []

    def count_documents(self, *a, **k):
        return self._real.count_documents(*a, **k) if self._real is not None else 0

    def __getattr__(self, attr):
        if attr in self._WRITES:
            def _rec(*a, **k):
                self._log.append((self._name, attr))
                return SimpleNamespace(upserted_id=None, matched_count=0, modified_count=0)
            return _rec
        raise AttributeError(attr)


def dry_store(real_store=None):
    """A GajjalaStore whose every collection reads through and records writes; `.writes` lists them.
    2026-10-27 (BUILD_SPEC27 §3.6): the dry store keeps the real store's `variant` (and its `shared` GG5 store, so the
    shared GG5 state reads as one) and records each write under the PHYSICAL name — a GG1 dry run reads through the real shared
    collections and its `writes` name `gajjala_1m_*` (GG5: physical = the name, unchanged)."""
    from . import store as ST
    real = real_store or ST.GajjalaStore()
    writes: list = []
    st = ST.GajjalaStore(colls={n: _RecordingColl(real.physical(n), real.coll(n), writes) for n in ST.ALL},
                         variant=real.variant, shared=getattr(real, "shared", None))
    st.writes = writes
    st.dry = True                                               # run_pass skips the A8 owner check (nothing lands)
    return st


# ── one pass ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _row_from_snapshot(sym: str, row: Optional[dict], session_iso: str) -> dict:
    """A carried name that did not qualify this pass: its row off the snapshot (dated the session — trap T6)."""
    from sepa import prices
    from . import scanner as SC
    if not isinstance(row, dict):
        return {}
    ep = prices.extended_print(row)
    prev = _num(row.get("prev_day_close"))
    if not ep or ep["date"] != session_iso or not prev or prev <= 0:
        return {}
    vol, src = SC._volume(row, session_iso)
    return {"symbol": sym, "price": float(ep["price"]), "prev_close": prev,
            "change_pct": round((float(ep["price"]) / prev - 1) * 100, 4), "volume": vol, "vol_src": src,
            "day_c": _num(row.get("close")), "tape_session": ep["session"]}


def _reg_gain_pct(row: dict) -> Optional[float]:
    c, p = _num(row.get("day_c")), _num(row.get("prev_close"))
    return round((c / p - 1) * 100, 2) if (c and p and p > 0) else None


# ── 🔄 the lease, split (2026-10-15 — DECISIONS5 C1, AMENDMENTS5 A5–A8) ─────────────────────────────────────────────
_LEASE_REASON = {"held": "lease held — another pass is running",
                 "gap": (f"lease held — a {GC.PASS_CADENCE_SEC // 60}-minute pass started under "
                         f"{GC.LEASE_MIN_GAP_SEC} s ago"),
                 "held_on_demand": "lease held — an on-open pass is still running",
                 "error": "lease held — the lease could not be claimed (store error)"}
_ON_DEMAND_REFUSED = "lease held — a pass is in flight (the open waits for it)"
_SUPERSEDED = "superseded — a 5-minute pass took the lease over; this on-open pass stopped writing"


class _Superseded(Exception):
    """Raised inside an on-open pass whose lease a cron took over (A8): nothing more is written."""


def _claim(st, now: datetime, deps: Deps, *, on_demand: bool, now_given: bool) -> tuple:
    """(claim, now, waited_s) — DECISIONS5 C1. An on-open claim never waits (it needs only "not held"). A cron claim
    that finds an ON-OPEN pass holding the lease sleeps ON_DEMAND_POLL_SEC and retries, at most
    CRON_WAIT_ON_DEMAND_SEC // ON_DEMAND_POLL_SEC times, then claims with take_over=True — a cron is never refused
    because of an open. Inside that wait an "error" verdict (the on-open released between the attempt and the classify
    read) RETRIES on the next poll (A7); the same race on the FIRST attempt retries ONCE at once (no sleep) — an open
    that ends just as the tick lands never costs the tick (C1); a second "error" is a real store fault → refused. Every
    cron claim stamps the gap clock with the TICK clock `base` (A6). `now` after a wait = the wall clock (cron) or the
    given clock + the time waited (tests / replays). `getattr` keeps a monkeypatched `claim_lease = lambda …: True`
    working."""
    from . import store as ST
    if on_demand:
        return st.claim_lease(now, source=ST.LEASE_ON_DEMAND), now, 0.0
    base, waited = now, 0.0
    claim = st.claim_lease(now, source=ST.LEASE_CRON, cron_start=base)
    if not claim and getattr(claim, "why", None) == "error":
        claim = st.claim_lease(now, source=ST.LEASE_CRON, cron_start=base)
    waiting = getattr(claim, "why", None) == "held_on_demand"
    for _ in range(int(GC.CRON_WAIT_ON_DEMAND_SEC // GC.ON_DEMAND_POLL_SEC)):
        if claim or not waiting:
            break
        deps.sleep(GC.ON_DEMAND_POLL_SEC)
        waited += GC.ON_DEMAND_POLL_SEC
        now = _utc(None) if not now_given else base + timedelta(seconds=waited)
        claim = st.claim_lease(now, source=ST.LEASE_CRON, cron_start=base)
        waiting = getattr(claim, "why", None) in ("held_on_demand", "error")
    if waiting and not claim:
        claim = st.claim_lease(now, source=ST.LEASE_CRON, take_over=True, cron_start=base)
    return claim, now, waited


def _bars_through(frames: dict) -> Optional[str]:
    """"HH:MM" — the newest closed 5-minute bar label any name was read through (C3: the served copy says "bars
    through", never "fresh bars"); None when no frame was read."""
    ts = [fr.as_of_bar_t5 for fr in (frames or {}).values() if getattr(fr, "as_of_bar_t5", None)]
    return max(ts)[11:16] if ts else None


def run_pass(now: Optional[datetime] = None, *, store=None, deps: Optional[Deps] = None, dry: bool = False,
             symbols: Optional[list] = None, on_demand: bool = False) -> dict:
    """One pass. -> the summary (also the pass doc's body). Never raises past a per-step failure: a step that breaks
    is logged and named in `errors`, and the pass still records.

    `on_demand=True` (2026-10-15 — call it through `run_on_demand`): the owner's on-open pass — the real store, the
    ON_DEMAND_BUDGET_SEC bar budget, no Yahoo, BOTH push gates dry, no /alerts row, its own pass doc, and the A8 token
    check before every write of its tail (a cron that took the lease over owns the board from then on)."""
    from . import bars as B
    from . import context as CX
    from . import scanner as SC
    from . import alerts as AL
    from . import potential as PT
    from . import store as ST
    from . import detectors as D
    from . import trader_names as TN
    from . import promo_names as PN
    from . import si_ssr_names as SSN
    from . import audited_pass as AP

    deps = deps or Deps()
    now_given = now is not None
    now = _utc(now)
    on_demand = bool(on_demand)
    if on_demand:
        dry = False                                             # an open always writes the store; its gates are dry
    et = now.astimezone(ET)
    session = et.date()
    session_iso = session.isoformat()
    out: dict = {"ran": False, "session": session_iso, "at_et": et.isoformat(), "dry": bool(dry), "errors": [],
                 "on_demand": on_demand}
    if not in_window(now):
        out["reason"] = "outside the pass window"
        return out
    st = store or (dry_store() if dry else ST.default())
    claim, now, waited = _claim(st, now, deps, on_demand=on_demand, now_given=now_given)
    cut = now if now_given else None                        # D13: the replay cut; a live pass is never cut
    out["lease"] = {"why": getattr(claim, "why", "claimed" if claim else "held"), "waited_s": waited,
                    "held_by": getattr(claim, "held_by", None)}
    if not claim:
        out["reason"] = (_ON_DEMAND_REFUSED if on_demand
                         else _LEASE_REASON.get(out["lease"]["why"], _LEASE_REASON["held"]))
        return out
    token = getattr(claim, "token", None)
    if waited:
        et = now.astimezone(ET)
        session = et.date()
        session_iso = session.isoformat()
        out.update({"at_et": et.isoformat(), "session": session_iso})
    guard_on = on_demand and not getattr(st, "dry", False)

    def mine() -> None:
        """A8: before every write of an on-open pass's tail — raise _Superseded once the token is not ours."""
        if guard_on and not st.lease_owner_is(token):
            raise _Superseded()

    t0 = deps.clock()
    frames: dict = {}
    try:
        out["ran"] = True
        rows, meta = deps.snapshot()
        rows = rows or {}
        good = (meta or {}).get("http") == 200 and bool(rows)
        out["snapshot"] = {k: (meta or {}).get(k) for k in ("http", "wall_s", "bytes", "n", "error")}
        mine()
        types = SC.ensure_type_map(st, session, fetch=deps.fetch_types, now=now)
        # The funnel says whether today's type filter ran on a COMPLETE map (a partial one keeps yesterday's types).
        tdoc = st.types_map() or {}
        out["types_meta"] = {"complete": bool(tdoc.get("complete")), "as_of": tdoc.get("as_of"), "n": tdoc.get("n")}
        result = SC.scan_rows(rows, now, session, types=types)
        # 📌 2026-10-27 — a flagged trader's fresh names join the candidates AFTER his scanner and BEFORE the hold-out
        # + the scan write (FENCED: a failure leaves `result` as the scanner built it)
        out["trader"] = TN.run_step(st, now, session, rows, result, types=types, deps=deps, good=good,
                                    refresh=(not dry and not on_demand and deps.trader_fetch is not None))
        if deps.promo_tags is not None:                         # 🎪 2026-10-29 — the same fence, after the 📌 step;
            pblock = PN.run_step(st, now, session, rows, result, types=types, reader=deps.promo_tags, good=good)
            if pblock is not None:                              # unwired / empty → no "promo" key, no promo_* count
                out["promo"] = pblock
        if deps.si_ssr_names is not None:                       # ⛔🔒🩳 2026-11-24 — the same fence, after the 🎪 step
            sblock = SSN.run_step(st, now, session, rows, result, types=types, reader=deps.si_ssr_names, good=good,
                                  on_open=on_demand)
            if sblock is not None:                              # unwired / failed snapshot → no "si_ssr" key
                out["si_ssr"] = sblock
        mine()
        SC.record_scan(st, session, now, result, fetch_splits=deps.fetch_splits)
        TN.recount(result)                                      # the hold-out rewrote counts["qualifiers"]
        PN.recount(result)                                      # 🎪 qualifiers = GG's rows only (no-op without one)
        SSN.recount(result)                                     # ⛔🔒 the same rule (no-op without an add)
        TN.trim_block(out["trader"], result)                    # critic F1: a split-held name leaves the 📌 block too
        if "promo" in out:
            PN.trim_block(out["promo"], result)
        if "si_ssr" in out:
            SSN.trim_block(out["si_ssr"], result)
        mine()
        out["ah_carry"] = SC.commit_ah_carry(st, session, now, result, meta)
        try:
            halts = deps.halts() or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: halts read failed: %s", type(exc).__name__)
            halts = {}
            out["errors"].append("halts")
        mine()
        CX.record_live_halts(st, session, halts)

        listed = SC.listed_symbols(st, session)
        for q in result["qualifiers"]:                          # a dry run recorded (not wrote) today's scan
            listed.setdefault(q["symbol"], {"since": session_iso, "last_qualified": session_iso, "day_n": 1,
                                            "of": GC.STAY_LISTED_SESSIONS + 1})
        names = sorted(listed)
        if symbols:
            want = [s.upper() for s in symbols]
            names = want if dry else [s for s in names if s in set(want)]
        q_rows = {q["symbol"]: q for q in result["qualifiers"]}
        stored = {d["symbol"]: (d.get("last") or {}) for d in st.scan_docs([session]) if d.get("symbol")}
        row_by = {s: (q_rows.get(s) or stored.get(s) or _row_from_snapshot(s, rows.get(s), session_iso))
                  for s in names}

        # float chain steps 1–2 (cache + Massive; no Yahoo yet — the 🎾 structure decides who goes first)
        mine()
        floats = CX.floats_for(names, now=now, status_lookup=deps.status_lookup, massive_lookup=deps.massive_lookup,
                               store=st, session=session, refine=False)
        mine()
        hist = CX.warm_squeeze_history(names, session, st, cap=GC.DAILY_MAX_NEW_PER_PASS, loader=deps.daily_loader)
        bar_stats: dict = {}
        # C2: the open's budget is short. A cron that WAITED for an open spends the wait out of its own budget, so it
        # still ends inside its tick's window (names past it keep their last read) — never overruns into the next tick.
        budget = GC.ON_DEMAND_BUDGET_SEC if on_demand else max(0.0, GC.PASS_BUDGET_SEC - waited)
        left = max(0.0, budget - (deps.clock() - t0))
        # 🎪 2026-10-29 (critic F3): GG's own names are read BEFORE the 📌 / 🎪 adds — frames_for skips the names that
        # would start past the deadline, so the adds go last, never GG's. A STABLE sort: with no add the order is
        # sorted(listed) exactly. The window's scan docs are read here once (they serve the 📌 / 🎪 tags below too).
        try:
            win_docs, win_err = st.scan_docs(SC._window(session)), None
        except Exception as exc:                                # noqa: BLE001
            win_docs, win_err = None, exc
        try:
            add_syms = (TN.added_symbols(win_docs, result["qualifiers"])
                        | PN.added_symbols(win_docs, result["qualifiers"])
                        | SSN.added_symbols(win_docs, result["qualifiers"])) if win_err is None else set()
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: add order unreadable: %s", type(exc).__name__)
            add_syms = set()
        # ⛔🔒 2026-11-24 (C1) — the ⛔🔒 ADDS: never handed to a push engine, held by 🧠. Fenced; an unreadable window
        # reads this pass's rows (an add of this pass is still held) AND — 2026-11-25 review (fail-open) — a carried name
        # with no row this pass is still an add when its stored read doc says so (_carried_adds), so a window fault
        # never lets 🎯 / 🧠 / 💧 / 🧪 ring an add kept listed from an earlier pass.
        try:
            if win_err is not None:
                raise win_err
            ss_adds = SSN.added_symbols(win_docs, result["qualifiers"])
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: si/ssr adds unreadable: %s", type(exc).__name__)
            ss_adds = (SSN.added_symbols((), result["qualifiers"])
                       | _carried_adds(st, session, names, result["qualifiers"]))
        frames = B.frames_for(sorted(names, key=lambda s: s in add_syms), session, now, load_day=deps.load_day,
                              budget_sec=left, stats=bar_stats)
        frames = {s: frames[s] for s in names if s in frames}   # every later step iterates in sorted(listed) order
        # K11 (2026-10-21, GG VR 0.4 "1M is a floor … it must SUSTAIN" — Ajay "keep what ever Gajjala says"): the
        # session volume THIS pass read (the qualifier row, else the snapshot row — scanner._volume); never the stored row.
        sv = {s: (q_rows.get(s) or _row_from_snapshot(s, rows.get(s), session_iso) or {}).get("volume") for s in frames}
        reads = {s: deps.read_all(fr.detector_frames(), {"symbol": s, "float_read": floats.get(s),
                                                          D.K11_CTX_KEY: sv.get(s)})
                 for s, fr in frames.items()}
        run_bases = _run_bases_of(frames, "gajjala pass")   # 📶 2026-11-15 — the base count, stored only (never ctx / alert_ctx)
        # ⛔🔒 C1: the push engines get the reads / frames WITHOUT the adds — the SAME dict objects when none is read
        held_adds = ss_adds & set(reads)
        pr = reads if not held_adds else {s: r for s, r in reads.items() if s not in held_adds}
        pf = frames if not held_adds else {s: f for s, f in frames.items() if s not in held_adds}
        if "si_ssr" in out:
            SSN.note_push_held(out["si_ssr"], result, len(held_adds))

        # float chain step 3 — paced Yahoo, 🎾-alive names first; a changed float re-reads ONLY the 🎾 setup.
        # Never on an on-open pass (C7: one snapshot + the minute fetches, like a cron pass — no Yahoo).
        yahoo: dict = {}
        if deps.refine_floats and not dry and not on_demand and frames:
            priority = {s: {"structure_alive": bool(((reads.get(s) or {}).get("reversal_squeeze") or {})
                                                    .get("meta", {}).get("structure_alive")),
                            "change_pct": (row_by.get(s) or {}).get("change_pct")} for s in names}
            state = {k: v for k, v in (st.get_state(CX.FLOAT_STATE_ID) or {}).items() if k in ("until", "n")}
            refined = CX.floats_for(names, priority=priority, state=state, now=now, status_lookup=deps.status_lookup,
                                    massive_lookup=deps.massive_lookup, sleep=deps.sleep, store=st, session=session,
                                    max_new=GC.FLOAT_MAX_NEW_PER_PASS, refine=True)
            yahoo = dict(state.get("yahoo") or {})
            for s, fr_read in refined.items():
                if fr_read.get("refined") or (fr_read.get("shares") != (floats.get(s) or {}).get("shares")):
                    floats[s] = fr_read
                    if s in frames:
                        reads[s]["reversal_squeeze"] = deps.read_all(frames[s].detector_frames(), {
                            "symbol": s, "float_read": fr_read, D.K11_CTX_KEY: sv.get(s)})["reversal_squeeze"]

        # ☀️ premarket levels (the 1-minute sum the board prefers) / 🌙 K10 confirm (after-hours passes)
        pm_levels = {}
        for s, fr in frames.items():
            try:
                lv = CX.pm_levels_for(_upto(fr.raw, cut), session)
            except Exception:                                   # noqa: BLE001
                lv = None
            if lv:
                pm_levels[s] = lv
        post = None
        if result.get("tape_session") == "afterhours":
            checked = {d["symbol"]: d for d in st.post_docs(session) if d.get("symbol")}

            def minutes(sym):
                if sym in frames:
                    return _upto(frames[sym].raw, cut)
                # Massive's spelling for class shares (MOG-A → MOG.A), as `bars.frames_for` does.
                from sepa.symbols import for_massive
                return _upto(deps.load_day(for_massive(sym), session, force=True, include_premarket=True,
                                           include_afterhours=True), cut)
            mine()
            p_rows, unchecked = CX.postmarket_confirm(result.get("k10_candidates") or [], checked, minutes,
                                                      cap=GC.AH_CONFIRM_MAX_PER_PASS, session=session, now=now,
                                                      store=st)
            post = {"rows": p_rows, "unchecked_n": unchecked}

        # the read docs the board serves
        try:                                                    # 📌 tags: the window's scan docs, this pass's rows win
            if win_err is not None:
                raise win_err
            tags = TN.tag_map(win_docs, result["qualifiers"])
            trader_adds = TN.added_symbols(win_docs, result["qualifiers"])
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: trader tags unreadable: %s", type(exc).__name__)
            tags, trader_adds = {}, set()
        try:                                                    # 🎪 2026-10-29 — the same read, its own fence
            if win_err is not None:
                raise win_err
            ptags = PN.tag_map(win_docs, result["qualifiers"])
            promo_adds = PN.added_symbols(win_docs, result["qualifiers"])
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: promo tags unreadable: %s", type(exc).__name__)
            ptags, promo_adds = {}, set()
        # 💋 2026-11-11 (Ajay: "Sort by relative volume, and closer to the EMA."): rel volume off the volume THIS pass
        # read (`sv`, the K11 number — never the stored row) ÷ the 50-session average, through the house sort engine
        # `drop10_tab.rvol_read` (projected in RTH). Display only: stored in the read doc's ctx, never in alert_ctx.
        avg_vol = hist.get("avg_vol") or {}
        if avg_vol:
            from chart_maps import drop10_tab as DT
            from supply_demand import momentum_burst as MB
            rv_tape, rv_half = MB.burst_session(result.get("tape_session"), et)
            rv_frac = MB.session_frac(rv_tape, et, half_day=rv_half)
        # ⛔🔒🩳 2026-11-24 — the tag of every read name (FENCED → {}); the open carries the last pass's tag (below)
        sstags = (SSN.ctx_tags(out["si_ssr"], list(frames), floats, ss_adds, today=session)
                  if "si_ssr" in out else None)
        alert_ctx: dict = {}
        pot_ctx: dict = {}
        gl_by: dict = {}                                        # 🧘 2026-11-27 — {SYM: {setup: block}}, frozen on a ring only
        gl_log: dict = {}                                       # 🧘 a check fault is logged ONCE per pass
        pb_log: dict = {}                                       # 📍 2026-12-02 — a pullback-lines fault is logged ONCE per pass
        for s, fr in frames.items():
            row = row_by.get(s) or {}
            fr_read = floats.get(s)
            chip = CX.halts_chip(s, halts)
            ctx = {"float": fr_read, "float_suspect": (fr_read or {}).get("suspect_text"),
                   "rotation": CX.rotation(row.get("volume"), fr_read), "halts": chip,
                   "psych": CX.psych_chips(row.get("price")), "squeeze_history": (hist.get("chips") or {}).get(s),
                   "last_halt_resume_et": (chip or {}).get("last_resume_et"), "reg_gain_pct": _reg_gain_pct(row)}
            tag = tags.get(s)
            if tag:                                             # keys only when tagged — untagged docs byte-unchanged
                ctx.update(trader=tag["trader"], trader_text=tag["trader_text"])
            ptag = ptags.get(s)
            if ptag:                                            # 🎪 the same rule: keys only when tagged
                ctx.update(promo=True, promo_text=ptag["promo_text"])
            av = avg_vol.get(s)
            if av is not None:                                  # 💋 the same rule: the key only when the average is known
                ctx["rvol"] = DT.rvol_read({"volume": sv.get(s)}, {"avg_vol50": av}, tape=rv_tape, frac=rv_frac,
                                            half_day=rv_half)
            prior = st.get_read(session, s) or {}
            if sstags is not None:                              # the key only when tagged — untagged docs byte-unchanged
                if sstags.get(s):
                    ctx[SSN.SOURCE] = sstags[s]
            elif on_demand and isinstance((prior.get("ctx") or {}).get(SSN.SOURCE), dict):
                ctx[SSN.SOURCE] = prior["ctx"][SSN.SOURCE]      # the open reads no tag source: the last pass's tag stays
            stopped = dict(prior.get("stopped_today") or {})
            for setup, r in (reads.get(s) or {}).items():
                if (r or {}).get("state") == "stopped" and setup not in stopped:
                    stopped[setup] = r.get("entry_bar_t") or et.isoformat()
            tile = {}
            for tf, suf in (("5m", "5"), ("15m", "15")):
                p = B.tile_payload(fr, tf)
                tile.update({f"bars{suf}": p["bars"], f"curves{suf}": p["curves"], f"vol_avg{suf}": p["vol_avg"]})
            p = B.tile_prior_payload(fr, "5m", from_et=GC.RS_TILE_PRIOR_FROM_ET)   # 🎾 the prior session's tail (2026-11-08), drawing only
            tile.update(bars5_prior=p["bars"], curves5_prior=p["curves"], vol_avg5_prior=p["vol_avg"])
            mine()
            rdoc = {"as_of_bar_t5": fr.as_of_bar_t5, "as_of_bar_t15": fr.as_of_bar_t15,
                    "setups": reads.get(s) or {}, "ctx": ctx, "tile": tile,
                    "listed": listed.get(s), "stopped_today": stopped}
            if isinstance(run_bases.get(s), dict):              # 📶 the key only when the count returned a block
                rdoc["run_bases"] = run_bases[s]
            gl = _gg_like_of(rdoc, s, gl_log)                   # 🧘 2026-11-27 — the key only when a setup was judged
            if gl:
                rdoc["gg_like"] = gl
                gl_by[s] = gl
            _pb_lines_into(rdoc, fr, s, pb_log)                 # 📍 2026-12-02 — the key only when there is a line
            st.upsert_read(session, s, rdoc, now=now)
            alert_ctx[s] = {"float_text": (fr_read or {}).get("text"), "price": row.get("price"),
                            "last_halt_resume_et": ctx["last_halt_resume_et"], "reg_gain_pct": ctx["reg_gain_pct"]}
            if tag:
                alert_ctx[s].update(trader=tag["trader"], trader_text=tag["trader_text"])
            if ptag:
                alert_ctx[s].update(promo=True, promo_text=ptag["promo_text"])
            pot_ctx[s] = ctx                                    # 🧠 the SAME dict the read doc stores (tab reads it)

        push_dry = bool(dry or on_demand)                       # K2: an open never sends, claims or records a row
        al_failed = False
        try:
            alerts = AL.run_pass(pr, pf, now, session, store=st, send=deps.send, owner=deps.owner,
                                 dry=push_dry, ctx=alert_ctx,
                                 **({"gg_like": gl_by} if gl_by else {}))   # 🧘 frozen on the claim only
        except Exception:                                       # noqa: BLE001 — D1: never silences the 🧠 gate
            log.exception("gajjala pass: the A+ gate failed")
            alerts, al_failed = {}, True
            out["errors"].append("alerts")
        out.update({"tape_session": result.get("tape_session"), "counts": result["counts"],
                    "strip": result["strip"], "n_listed": len(names), "n_read": len(reads), "bars": bar_stats,
                    "alerts": alerts, "floats": yahoo, "status": "ok" if good else "failed",
                    "qualifiers": [q["symbol"] for q in result["qualifiers"]
                                   if q.get("source") not in (TN.SOURCE, PN.SOURCE, SSN.SOURCE)],
                    "premarket": {"pm_levels": pm_levels}, "postmarket": post,
                    "bars_through_et": _bars_through(frames),
                    "aplus": sorted(f"{s}:{k}" for s, rs in reads.items() for k, r in rs.items()
                                    if (r or {}).get("state") == "aplus")})
        if al_failed:
            out["status"] = "error"

        try:                                                    # 🧪 2026-11-01 — the audit overlay: reads THIS pass, writes ONLY gajjala_audited_*, never a key of `out`
            mine()
            gga = AP.store_for(st, deps)
            if gga is not None:
                AP.run_step(st, gga, pr, pf, now, session, alert_ctx=alert_ctx, owner=deps.owner, dry=dry,
                            push_dry=push_dry,
                            record_status=None if (dry or on_demand) else deps.record_audited_status,
                            strip=result.get("strip"), floats=floats, session_volume=sv)
        except _Superseded:
            raise
        except Exception:                                       # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc and return stay byte-identical)
            log.exception("gajjala pass: the audit overlay failed")

        # 🧠 potentials — AFTER the pass summary, in its OWN try (AMENDMENTS4 D1). D2: the price is the 5-minute
        # frame's latest close first, else THIS pass's row (a qualifier or the live snapshot) — never the stored row.
        live_rows = {s: (q_rows.get(s) or _row_from_snapshot(s, rows.get(s), session_iso)) for s in frames}
        try:
            # A2 (2026-10-27): a 📌 add's push is HELD under GG's volume floor — sv, the number K11 reads
            out["potential"] = PT.run_pass(reads, frames, now, session, store=st, ctx=pot_ctx, rows=row_by,
                                           send=deps.send_potential, owner=deps.owner, dry=push_dry,
                                           tape=result.get("tape_session"), live_rows=live_rows,
                                           trader_hold={s: sv.get(s) for s in trader_adds if s in frames},
                                           # 🎪 the SAME hold for a 🎪 add — None (no count key) when no source ran
                                           promo_hold=({s: sv.get(s) for s in promo_adds if s in frames}
                                                       if ("promo" in out or promo_adds) else None),
                                           # ⛔🔒 C1 — an add is tracked, never rung; None when no source ran
                                           si_ssr_hold=(frozenset(ss_adds & set(frames))
                                                        if ("si_ssr" in out or ss_adds) else None),
                                           # 2026-11-11 — the ⚡ break watch's 1M floor: `last.session_volume`
                                           session_volume=sv,
                                           **({"gg_like": gl_by} if gl_by else {}))   # 🧘 frozen on the claim only
        except Exception:                                       # noqa: BLE001
            log.exception("gajjala pass: the potential gate failed")
            out["errors"].append("potential")
            out["potential"] = {}
        if (deps.vol_dried is not None and not push_dry           # 💧 2026-11-24 — after the 🧠 step, its OWN try (never an open)
                and "tracked_today" in (out.get("potential") or {})):
            try:
                vd = deps.vol_dried(st, pr, pf, now, session, volume=sv, ctx=pot_ctx, owner=deps.owner)
                log.info("gajjala pass: 💧 vol dried %s", {k: n for k, n in (vd or {}).items() if n})
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the 💧 vol dried push failed")
        if deps.fade_cross is not None and not push_dry:       # 🔀 2026-11-15 — the ➖ cross push, its OWN try (never an open)
            try:
                xc = deps.fade_cross(pr, pf, now, session, store=st, owner=deps.owner, volume=sv)
                log.info("gajjala pass: 🔀 fade cross %s", {k: n for k, n in (xc or {}).items() if n})
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the 🔀 fade cross push failed")
        if deps.divergence is not None and not push_dry:       # 🧨 2026-11-18 — the record, its OWN try (never an open)
            try:
                dv = deps.divergence(st, frames, now, session)
                log.info("gajjala pass: 🧨 divergence %s", dv)
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the 🧨 divergence record failed")
        if deps.high_si_cross is not None and not push_dry:    # 🩳 2026-11-23 — the High SI 9/21 cross push (never an open)
            hs_counts, hs_reason = {}, None
            try:
                hs_counts = deps.high_si_cross(st, pf, now, session, floats=floats, volume=sv,
                                               owner=deps.owner) or {}
                log.info("gajjala pass: 🩳 high SI cross %s", {k: n for k, n in hs_counts.items() if n})
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the 🩳 high SI cross push failed")
                hs_reason = "pass error: high SI cross"
            if deps.record_high_si_status is not None:
                try:
                    deps.record_high_si_status(dict(hs_counts), now, hs_reason)
                except Exception as exc:                        # noqa: BLE001
                    log.warning("gajjala pass: /alerts 🩳 row failed: %s", exc)
        if deps.ssr is not None and not push_dry:              # ⛔ 2026-11-23 — the SSR read, its OWN try (never an open, never a dry run)
            try:
                sr = deps.ssr(rows, frames, now, session, followed=names, good=good)
                log.info("gajjala pass: ⛔ ssr %s", sr)
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the ⛔ SSR read failed")
        if deps.si_entry is not None and not push_dry:         # 🩳 2026-11-27 — the on-entry SI check queue, its OWN try
            try:
                se = deps.si_entry(list(names), session_iso)
                log.info("gajjala pass: 🩳 si entry %s", {k: (se or {}).get(k) for k in ("queued", "spawned", "reason")})
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the 🩳 si entry queue failed")
        if deps.day_read is not None and not dry:              # 🌫️ 2026-11-15 — ONE read per pass; information only
            try:
                if on_demand:
                    mine()                                      # A8: the token check before this write of the tail
                deps.day_read(st, now, session)                 # a bare statement: nothing of it is bound or read here
            except _Superseded:
                raise
            except Exception:                                   # noqa: BLE001 — NEVER out["errors"] (GG5's pass doc stays byte-identical)
                log.exception("gajjala pass: the day read failed")
        if on_demand:
            mine()                                              # the pass doc is the tail's last write
    except _Superseded:
        out["superseded"] = 1
        out["status"] = "superseded"
        out["reason"] = _SUPERSEDED
        log.info("gajjala on-open pass: %s", _SUPERSEDED)
    except Exception as exc:                                    # noqa: BLE001
        log.exception("gajjala pass failed")
        out["errors"].append(type(exc).__name__)
        out["status"] = "error"
    finally:
        out["wall_s"] = round(deps.clock() - t0, 3)
        _finish(st, now, session, out, deps, on_demand=on_demand, token=token)
    return out


def run_on_demand(now: Optional[datetime] = None, *, store=None, deps: Optional[Deps] = None) -> dict:
    """CONTRACT — 🔄 the owner's on-open pass (Ajay 2026-10-15: "When ever I open Gajjala's intiate a new scan of stocks.
    In that moment and if there are any enterable stocks on the top which I see in potential i guess"; DECISIONS5 K2,
    C1–C7). = run_pass(on_demand=True): the real store, the ON_DEMAND_BUDGET_SEC bar budget (names past it keep their
    last read — C2), no Yahoo (C7), BOTH push gates dry (an open never rings: no send, no claim, no tracker write, no
    shadow row), no /alerts row (K2), the pass doc `"{date}|{HH:MM:SS}|open"` with `on_demand: True` and `finished_at`
    (C5), "latest" moved only forward and only when a name was re-read (A13), "latest_cron" never (A10). The lease: an
    on-open claim needs only "not held" (refused → `reason` = "lease held — a pass is in flight …", no snapshot); a cron
    that took it over makes this pass stop writing (`status` "superseded", A8). Runs ONLY in its own process —
    `python -m chart_maps.gajjala.run --on-demand`, which chart_maps/gajjala/on_demand.py spawns (A1); never by the cron
    and never inside the api process. -> the run_pass summary (+ `on_demand`, `lease`, `bars_through_et`)."""
    return run_pass(now, store=store, deps=deps or Deps(refine_floats=False), on_demand=True)


def _finish(st, now: datetime, session: date, out: dict, deps: Deps, *, on_demand: bool = False,
            token: Optional[str] = None) -> None:
    """The pass doc (the board's as_of / strip / ☀️ / 🌙), the /alerts row, the lease — each best-effort. An on-open
    pass (2026-10-15) writes its OWN pass doc and NO /alerts row; a superseded one (A8) writes no doc — it only sends
    its token-guarded release: after a real take-over the token matches nothing and nothing changes; after a FAILED
    owner read (lease_owner_is fails closed) it frees the open's own lease, so the next cron never waits on it.
    The A8 owner check runs here too, before the pass doc: a body that raised an ordinary exception after a take-over
    never reached its last `mine()`, and its error doc is still a write (final critic 2026-10-16)."""
    from . import store as ST
    if (on_demand and not out.get("superseded") and not getattr(st, "dry", False)
            and not st.lease_owner_is(token)):
        out["superseded"] = 1
        out["status"] = "superseded"
        out["reason"] = _SUPERSEDED
        log.info("gajjala on-open pass: %s", _SUPERSEDED)
    if out.get("superseded"):
        try:
            st.release_lease(now, token)                        # token-guarded: never frees the cron's lease
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: lease release failed: %s", exc)
        return
    body = {k: out.get(k) for k in ("tape_session", "counts", "strip", "n_listed", "n_read", "bars", "alerts",
                                    "status", "errors", "wall_s", "premarket", "postmarket", "ah_carry", "potential",
                                    "on_demand", "bars_through_et", "lease", "trader")}
    if "promo" in out:                                          # 🎪 2026-10-29 — only when the source ran (GG5 bytes)
        body["promo"] = out["promo"]
    if "si_ssr" in out:                                         # ⛔🔒🩳 2026-11-24 — the same rule; never its tag map
        from . import si_ssr_names as SSN
        body["si_ssr"] = SSN.stored_block(out["si_ssr"])
    body["snapshot_meta"] = out.get("snapshot")
    body["types_meta"] = out.get("types_meta")
    body["finished_at"] = now + timedelta(seconds=float(out.get("wall_s") or 0))
    try:
        if on_demand:
            st.record_pass(session, now, body,
                           hhmm=now.astimezone(ET).strftime("%H:%M:%S") + "|" + ST.ON_DEMAND_PASS_SUFFIX,
                           source=ST.LEASE_ON_DEMAND, latest_if_newer=True,
                           move_latest=bool(out.get("n_read")))   # A13: nothing re-read → "latest" stays put
        else:
            st.record_pass(session, now, body)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala pass: pass doc failed: %s", exc)
    if not on_demand:
        # K2: the /alerts rows stay the cron's "what pushed / why quiet" — an open writes neither
        counts = dict(out.get("alerts") or {})
        counts.update({"candidates": out.get("n_read") or 0, "listed": out.get("n_listed") or 0,
                       "qualifiers": len(out.get("qualifiers") or [])})
        pc = out.get("counts") if isinstance(out.get("counts"), dict) else {}
        if "promo" in out and "promo_added" in pc:              # 🎪 the /alerts row's count — only when it ran
            counts["promo_added"] = pc["promo_added"]
        reason = None if out.get("status") == "ok" else (
            "snapshot failed — listed names read off the stored scan" if out.get("status") == "failed"
            else "pass error: " + ", ".join(out.get("errors") or []))
        try:
            deps.record_status(counts, now, reason)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: /alerts row failed: %s", exc)
        # 🧠 its own row and its own reason: a failed A+ gate never marks it, a failed potential gate always does (D1)
        errs = out.get("errors") or []
        if "potential" in errs:
            pot_reason = "pass error: potential"
        elif "potential" in out:
            pot_reason = ("snapshot failed — listed names read off the stored scan" if out.get("status") == "failed"
                          else None)
        else:
            pot_reason = reason
        try:
            deps.record_potential_status(dict(out.get("potential") or {}), now, pot_reason)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: /alerts potential row failed: %s", exc)
    try:
        st.release_lease(now, token)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala pass: lease release failed: %s", exc)


# ── CLI ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _spawn_1m() -> None:
    """🚩 The 1-minute page (2026-10-27, BUILD_SPEC27 §3.6 — Ajay "do the same logic of Gajjalas but on 1 min
    candles"): at the end of the CRON pass, SPAWN the GG1 loop as a DETACHED child and return at once — never the loop
    in-process (supercronic runs without -overlapping: a 🚩 job still running at the next tick makes it SKIP that live
    pass). Only when run_1m.enabled() (the GAJJALA_1M_ENABLED constant and env). Fenced: one log line, never raises,
    never changes the exit code. Not on --dry-run / --now / --on-demand / --symbols."""
    try:
        from . import run_1m as R1
        if not R1.enabled():
            log.info("gajjala 1m loop: off (GAJJALA_1M_ENABLED — the page retired 2026-11-18) — not spawned")
            return
        ok = R1.spawn_loop()
        log.info("gajjala 1m loop: %s", "spawned" if ok else "spawn failed")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala 1m loop: spawn step failed: %s", type(exc).__name__)


def _spawn_luk() -> None:
    """🥇 Luk's (2026-11-01): at the end of the CRON pass, SPAWN the Luk pass as a DETACHED child (the run_1m rule —
    never in-process). Only when chart_maps.luk.run.enabled(). Fenced: one log line, never raises, never changes the
    exit code. Not on --dry-run / --now / --on-demand / --symbols."""
    try:
        from chart_maps.luk import run as LR
        if not (LR.enabled() and LR.in_window()):                 # [fixed: C11] env/const off OR outside 04:00–16:05 ET → no child
            log.info("luk pass: off or outside its window — not spawned")
            return
        ok = LR.spawn_child()
        log.info("luk pass: %s", "spawned" if ok else "spawn failed")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk pass: spawn step failed: %s", type(exc).__name__)


def _spawn_watch() -> None:
    """👀 Gajjala's Watch (2026-11-15 — Ajay "I need dashboard to add tickers to Gajjalas watch dashboard … I need alerts
    on these from 1 min"): at the START of the CRON path (before the store, the lease and run_pass — the minute loop's
    iteration 0 must read the bar that closed at the tick), SPAWN the watch's minute loop as a DETACHED child and go on
    at once — never in-process (the run_1m rule). No Mongo or provider read here: the loop reads the owner's list
    itself. Only when the watch is on (its constant and env switch). Fenced: one log line, never raises, never changes
    the exit code. Not on --dry-run / --now / --on-demand / --symbols / --at-bar-close."""
    try:
        from chart_maps.gajjala_watch import colls as WCO
        from chart_maps.gajjala_watch import constants as WC
        from . import run_1m as R1
        if not WCO.enabled():
            log.info("gajjala watch: off — not spawned")
            return
        proc = R1._popen(list(WC.ARGV_LOOP), WC.PROC_NAME_LOOP)
        log.info("gajjala watch: spawned (pid %s)", getattr(proc, "pid", None))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch: spawn step failed: %s", type(exc).__name__)


def dry_deps() -> Deps:
    """Every writer and sender a recorder (the store side is `dry_store`)."""
    sent: list = []
    status: list = []
    sent_potential: list = []
    status_potential: list = []
    d = Deps(load_day=_dry_load_day, status_lookup=_dry_status_lookup, refine_floats=False,
             send=lambda owner, payload: (sent.append(payload), {"sent": 0, "failed": 0, "total_targets": 0})[1],
             record_status=lambda counts, now, reason=None: (status.append(counts), False)[1],
             send_potential=lambda owner, payload: (sent_potential.append(payload),
                                                    {"sent": 0, "failed": 0, "total_targets": 0})[1],
             record_potential_status=lambda counts, now, reason=None: (status_potential.append(counts), False)[1])
    d.sent, d.status = sent, status                             # type: ignore[attr-defined]
    d.sent_potential, d.status_potential = sent_potential, status_potential   # type: ignore[attr-defined]
    return d


def _cron_deps() -> Deps:
    """The cron path's Deps — the 📌 in-pass re-read, the 🎪 tags, the 🌫️ day read, the 🔀 fade cross (2026-11-15), the 🧨
    divergence record (2026-11-18), the ⛔ SSR read (2026-11-23, fenced import), the 💧 vol dried push (2026-11-24) and the 🩳
    on-entry SI check queue (2026-11-27) on, everything else the
    defaults. ONE definition (GG LIVE spec §3.4, 2026-11-09): run.main's cron path and the ⏱ bar-close child in `on`
    mode (bar_close.wait_and_run) both call run_pass with it."""
    from . import trader_names as TN
    from . import promo_names as PN
    from . import day_read as DR                                # 🌫️ 2026-11-15 — lazy: the day read's engine wrapper
    from . import alerts as AL                                  # 🔀 2026-11-15 — the ➖ Fade 9 / 21 EMA cross push
    from . import divergence as DV                              # 🧨 2026-11-18 — the divergence record's pass step
    from . import high_si_cross as HSX                          # 🩳 2026-11-23 — the High SI 9 / 21 EMA cross push (built OFF)
    from . import vol_dried as VD                               # 💧 2026-11-24 — the "Armed, volume dried" push + tracker
    d = Deps(trader_fetch=TN.default_fetch, promo_tags=PN.default_tags, day_read=DR.run_step)
    d.fade_cross = AL.run_fade_cross
    d.divergence = DV.run_step
    d.high_si_cross = HSX.run_step
    d.record_high_si_status = _record_high_si_status
    d.vol_dried = VD.run_step
    from . import si_ssr_names as SSN                           # ⛔🔒🩳 2026-11-24 — the stored SI / SSR / Reg SHO tags
    d.si_ssr_names = SSN.default_reader
    try:                                                        # ⛔ 2026-11-23 — the SSR read; a failed import leaves the step off
        from short_interest import ssr as SSR
        d.ssr = SSR.record_pass
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala pass: the ⛔ SSR step is not wired: %s", type(exc).__name__)
    d.si_entry = _si_entry                                      # 🩳 2026-11-27 — the on-entry SI check (lazy import inside)
    return d


def _si_entry(names, session_iso) -> dict:
    """🩳 2026-11-27 (SPEC sicheck §3.5) — the cron pass's hook: every listed name → the entry check's enqueue under the
    🚩 source (the row's `_id` dedupes per session). entry_check is imported HERE, lazily, by the ONE plain import line
    below (the second line of this module that names the SI package, beside the ⛔ SSR import in _cron_deps), so a
    failed import is run_pass's fenced exception, never an import error of this module."""
    from short_interest import entry_check as EC
    return EC.enqueue(list(names), session_iso, EC.SRC_GAJJALA)


def _spawn_bar_close() -> None:
    """⏱ Bar close + settle (2026-11-09, GG LIVE spec §3.4 — Ajay "make it more live with websockets or something else
    where there is a low latency monitoring on the prices action changes"): at the end of the CRON pass, SPAWN the
    bar-close child (`--at-bar-close`) DETACHED and return at once — the 1-minute loop's rule, never in-process. Not
    when bar_close.mode() is "off". Fenced: one log line, never raises, never changes the exit code. Not on --dry-run /
    --now / --on-demand / --symbols / --at-bar-close (the child never spawns a child)."""
    try:
        from . import bar_close as BC
        if BC.mode() == "off":
            log.info("gajjala bar-close: off (GAJJALA_BAR_CLOSE_MODE) — not spawned")
            return
        ok = BC.spawn_child()
        log.info("gajjala bar-close: %s", "spawned" if ok else "spawn failed")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala bar-close: spawn step failed: %s", type(exc).__name__)



def _spawn_tape_tags() -> None:
    """🏷 tape + premarket tags (2026-12-10, spec tapetags §3.4): at the END of the CRON pass, SPAWN the tags child
    DETACHED (the run_1m rule — never in-process). Fenced: one log line, never raises, never changes the exit code.
    Not on --dry-run / --now / --on-demand / --symbols."""
    try:
        from chart_maps.gg_tags import runner as TT
        if not TT.enabled():
            log.info("gg tape tags: off — not spawned")
            return
        log.info("gg tape tags: %s", "spawned" if TT.spawn() else "spawn failed")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: spawn step failed: %s", type(exc).__name__)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chart_maps.gajjala.run", description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="record every write and send; touch nothing")
    ap.add_argument("--json", action="store_true", help="print the pass summary as JSON")
    ap.add_argument("--now", help="ISO clock to replay (default: now)")
    ap.add_argument("--symbols", help="comma list: narrow the names read (a dry run reads them even when not listed)")
    ap.add_argument("--on-demand", action="store_true",
                    help="the owner's on-open pass (run_on_demand: push gates dry, short budget, no Yahoo) — 2026-10-15")
    ap.add_argument("--at-bar-close", action="store_true",
                    help="⏱ the bar-close child (bar_close.wait_and_run; the cron path spawns it) — 2026-11-09")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.at_bar_close:                                       # ⏱ GG LIVE §3.4: its own refusals, wall clock, no child
        from . import bar_close as BC
        res = BC.wait_and_run()
        return 1 if res.get("status") == "error" else 0
    now = datetime.fromisoformat(args.now) if args.now else None
    if now is not None and now.tzinfo is None:
        now = now.replace(tzinfo=ET)                            # a naive --now is ET (the house rule), never UTC
    syms = [s.strip() for s in (args.symbols or "").split(",") if s.strip()] or None
    if not in_window(_utc(now)):                                # C6: the window check stays first (on-open too)
        log.info("gajjala pass: outside %s–%s ET on a market day — nothing to do", GC.PASS_OPEN_ET, GC.PASS_CLOSE_ET)
        return 0
    # AMENDMENTS10 F7: a --now replay that is not --dry-run refuses. --on-demand is exempt because the on-open pass is
    # dry by construction: run_pass sets push_dry = bool(dry or on_demand), so it never sends, claims or records (K2).
    if args.now and not args.dry_run and not args.on_demand:
        log.warning("gajjala pass: a --now replay rings the real sender unless --dry-run; refusing")
        return 2
    if not args.dry_run and not args.on_demand and not syms and not args.now:
        _spawn_watch()                                          # 👀 the watch's minute loop (2026-11-15): cron path, at the START
    if args.dry_run:
        if args.on_demand:
            out = run_on_demand(now, store=dry_store(), deps=dry_deps())
        else:
            out = run_pass(now, store=dry_store(), deps=dry_deps(), dry=True, symbols=syms)
    else:
        from . import store as ST
        st = ST.default()
        st.ensure_indexes()
        try:                                                    # 🧪 2026-11-01 — the audit overlay's own collections only
            from . import variant as V
            ST.for_variant(V.GGA).ensure_indexes()
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala pass: the audited store's indexes failed: %s", type(exc).__name__)
        if args.on_demand:
            from . import promo_names as PN
            from . import day_read as DR                        # 🌫️ 2026-11-15 — lazy: the day read's engine wrapper
            out = run_on_demand(now, store=st, deps=Deps(promo_tags=PN.default_tags, day_read=DR.run_step))
        else:
            out = run_pass(now, store=st, deps=_cron_deps(), symbols=syms)
            if not syms and not args.now:
                _spawn_1m()                                     # 🚩 1-minute page (2026-10-27): the cron path only
                _spawn_luk()                                    # 🥇 Luk's (2026-11-01): the same cron-only rule
                _spawn_bar_close()                              # ⏱ bar close + settle (2026-11-09): the same rule
                _spawn_tape_tags()                              # 🏷 tape + premarket tags (2026-12-10): the same rule
    if args.json:
        print(json.dumps(out, default=str))
    elif args.on_demand:
        log.info("gajjala on-open pass: %s", {k: out.get(k) for k in ("ran", "status", "n_listed", "n_read", "bars",
                                                                        "wall_s", "lease", "reason")})
    else:
        log.info("gajjala pass: %s", {k: out.get(k) for k in ("ran", "status", "n_listed", "n_read", "alerts",
                                                                "wall_s", "lease", "reason")})
    return 1 if out.get("status") == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
