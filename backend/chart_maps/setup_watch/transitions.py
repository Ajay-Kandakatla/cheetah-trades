"""🔔 The setup watch — which events a pass adds (spec §3.2, 2026-12-30). PURE: stored docs in, events out.

BASELINES ARE PER FEED. A feed's block keeps {last_at, baseline_at, baseline_why, seen}; `feed_reason` says when a read is
a baseline (first run, restart, gap). A baseline read adds what it finds to `seen` and emits nothing — except a break
of the opening range, which is recorded as "broke before we saw it". A feed that was not read keeps its old block, so one
missing board can never turn into a flood of false "new" names (the caller simply does not call `next_block`).

NEW NAMES. Luk rows count only once they are screened on daily bars; a row still waiting for them is counted in
`unscreened`. A Gajjala name must also be `listed.since` this session. One event per name however many lists it joins.
"""
from __future__ import annotations

import logging
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS

from . import classify as CL
from . import constants as WC

log = logging.getLogger("chart_maps.setup_watch.transitions")

LUK_SCREENS = ("premarket", "leader", "potent")       # the three lists of a luk_screens doc, in his order
LUK_POTENTIAL_SETUPS = ("pullback_reversal", "inside_day_pdh")
LUK_BOARD_TAG, GAJJALA_TAG = "luk_board", "gajjala"
NOT_APLUS_KEYS = ("chase", "stop_too_wide", "not_judged", "no_first_candle")


# ── the baselines ────────────────────────────────────────────────────────────────────────────────────────────────
def feed_reason(block, *, src_at, boot_changed: bool) -> Optional[str]:
    """Why this read of a feed is a baseline: "first_run" | "restart" | "gap" | None (a normal read)."""
    last = CL.utc((block or {}).get("last_at"))
    if last is None:
        return "first_run"
    if boot_changed:
        return "restart"
    return "gap" if (CL.utc(src_at) - last).total_seconds() > WC.CONTINUITY_SEC else None


def next_block(block, *, src_at, now, reason: Optional[str], present: set, unscreened: Optional[set] = None) -> dict:
    """The feed's block after a read. `seen` only grows. `unscreened` (the Luk list only) = the names waiting for daily
    bars in this read: kept from pass to pass, and dropped once the name is present and screened."""
    old = block if isinstance(block, dict) else {}
    out = {"last_at": CL.utc(src_at), "baseline_at": CL.utc(now) if reason else old.get("baseline_at"),
           "baseline_why": reason or old.get("baseline_why"),
           "seen": sorted(set(old.get("seen") or ()) | set(present or ()))}
    if unscreened is not None:
        screened = set(present or ()) - set(unscreened)
        out["unscreened"] = sorted((set(old.get("unscreened") or ()) | set(unscreened)) - screened)
    return out


# ── the lists ────────────────────────────────────────────────────────────────────────────────────────────────────
def _screen_rows(screens_doc):
    for key in LUK_SCREENS:
        for r in (screens_doc or {}).get(key) or []:
            if isinstance(r, dict) and r.get("symbol"):
                yield key, str(r["symbol"]).upper(), r


def luk_tags(screens_doc) -> dict:
    """{SYM: ["luk_leader", …]} — every row of the three screens, screened on daily bars or not."""
    out: dict = {}
    for key, sym, _r in _screen_rows(screens_doc):
        out.setdefault(sym, []).append(f"luk_{key}")
    return out


def luk_members(screens_doc) -> tuple:
    """({SYM: [tags]} the rows screened on daily bars, {SYM} the rows still waiting for them). A row is screened only
    when it says so (`daily_pending` is False)."""
    pending = {sym for _k, sym, r in _screen_rows(screens_doc) if r.get("daily_pending") is not False}
    return {s: t for s, t in luk_tags(screens_doc).items() if s not in pending}, pending


def gg_members(gg_reads, session_iso: str) -> tuple:
    """({SYM} on Gajjala's board, {SYM} listed since this session)."""
    rows = [(str(d["symbol"]).upper(), d["listed"]) for d in gg_reads or []
            if isinstance(d, dict) and d.get("symbol") and isinstance(d.get("listed"), dict)]
    return {s for s, _l in rows}, {s for s, li in rows if li.get("since") == session_iso}


def member_events(luk, gg, blocks: dict, reasons: dict, on_file: dict, *, session_iso, now, at, snapshot_at) -> tuple:
    """(events, [(event_id, tag)] to add). `luk` / `gg` = luk_members / gg_members of a list READ this pass, else None;
    `reasons` = {feed: baseline reason | None}. Names on a list at its baseline never fire."""
    screened = luk[0] if luk else {}
    board, since = gg if gg else (set(), set())
    tags = {s: list(t) for s, t in screened.items()}
    for s in board:
        tags.setdefault(s, []).append(GAJJALA_TAG)

    def unseen_on(feed: str, names, read) -> set:
        if not read or reasons.get(feed):
            return set()
        return set(names) - set((blocks.get(feed) or {}).get("seen") or ())

    new_luk, new_gg = unseen_on("luk_list", screened, luk), unseen_on("gg_list", since, gg)
    events, adds = [], []
    clock = CL.hhmm(now)
    for sym in sorted(tags):
        _id = CL.event_id(CL.MEM, session_iso, sym, WC.MEM_SETUP, CL.NEW)
        if _id in on_file:
            have = (on_file[_id] or {}).get("lists") or {}
            adds += [(_id, t) for t in tags[sym] if t not in have]
            continue
        new_on = [b for b, names in (("luk", new_luk), ("gajjala", new_gg)) if sym in names]
        if new_on:
            events.append(CL.member_event(sym, session_iso=session_iso, now=now, at=at, new_on=new_on,
                                          lists={t: clock for t in tags[sym]}, snapshot_at=snapshot_at))
    return events, adds


# ── the opening range ────────────────────────────────────────────────────────────────────────────────────────────
def _plan(read: dict) -> dict:
    return {k: read.get(k) for k in ("trigger", "stop", "stop_src", "risk_pct", "r_usd", "lod")}


def _luk_event(family, state, doc, read, setup, *, session_iso, now, at, quotes, lists) -> dict:
    sym = str(doc["symbol"]).upper()
    broke = state in CL.TERMINAL
    facts = doc.get("facts")
    return CL.make_event(family, state, sym, setup, session_iso=session_iso, now=now, at=at, board="luk",
                         read_src=CL.REREAD if doc.get("refresh_only") else CL.RING, lists=lists.get(sym) or {},
                         frame=read.get("frame"), bar_t=read.get("entry_bar_t") if broke else read.get("as_of_bar_t"),
                         plan=_plan(read), criteria=CL.precheck(read, facts), facts=facts, quote=quotes(sym),
                         engine_state=read.get("state"))


def _reads_of(docs, setup: str):
    """(doc, read) of every doc that holds one; a doc that cannot be read is skipped, never the rest."""
    for d in docs or []:
        if not isinstance(d, dict) or not d.get("symbol"):
            continue
        r = (d.get("setups") or {}).get(setup) if isinstance(d.get("setups"), dict) else None
        if isinstance(r, dict):
            yield d, r


def orh_events(docs, *, session_iso, now, at, on_file: dict, seen: set, baseline: bool, quotes, lists) -> tuple:
    """(events, counts, forming ids present). `docs` = this pass's Luk reads; `quotes(SYM)` → Quote; `lists` = {SYM:
    {tag: "HH:MM"}}. `counts` = {"dup", "not_aplus": {…}}."""
    events, present = [], set()
    counts = {"dup": 0, "not_aplus": {k: 0 for k in NOT_APLUS_KEYS}}
    states = (CL.FORMING, CL.CONFIRMED, CL.EARLIER, CL.EXPIRED)
    for d, r in _reads_of(docs, WC.ORH_SETUP):
        sym = str(d["symbol"]).upper()
        try:
            ids = {s: CL.event_id(CL.ORH, session_iso, sym, WC.ORH_SETUP, s) for s in states}
            known = {s for s, i in ids.items() if i in on_file or i in seen}
            why = CL.not_aplus_reason(r)
            if why:
                counts["not_aplus"][why] += 1
            if r.get("state") == "forming" and not CL.window_over(d.get("as_of_bar_t5"), now):
                present.add(ids[CL.FORMING])
            state = CL.orh_state(r, known=known, forming_on_file=ids[CL.FORMING] in on_file, baseline=baseline,
                                 as_of_bar_t5=d.get("as_of_bar_t5"), now=now, at=at)
            if state is None or state in known:
                counts["dup"] += 1 if known else 0
                continue
            events.append(_luk_event(CL.ORH, state, d, r, WC.ORH_SETUP, session_iso=session_iso, now=now, at=at,
                                     quotes=quotes, lists=lists))
        except Exception as exc:                                # noqa: BLE001 — one bad name never stops the rest
            log.warning("setup watch: opening range skipped for %s: %s", sym, type(exc).__name__)
    return events, counts, present


# ── the other setups ─────────────────────────────────────────────────────────────────────────────────────────────
def luk_potentials(docs, *, session_iso, now, at, on_file: dict, seen: set, quotes, lists) -> tuple:
    """(events, ids present) — Luk's pullback and inside day while the engine reads `forming`."""
    events, present = [], set()
    for setup in LUK_POTENTIAL_SETUPS:
        for d, r in _reads_of(docs, setup):
            if r.get("state") != "forming":
                continue
            _id = CL.event_id(CL.POT, session_iso, d["symbol"], setup, CL.FORMING)
            present.add(_id)
            if _id in on_file or _id in seen:
                continue
            try:
                events.append(_luk_event(CL.POT, CL.FORMING, d, r, setup, session_iso=session_iso, now=now, at=at,
                                         quotes=quotes, lists=lists))
            except Exception as exc:                            # noqa: BLE001
                log.warning("setup watch: %s skipped for %s: %s", setup, d["symbol"], type(exc).__name__)
    return events, present


def own_route(pot: dict) -> dict:
    """What Gajjala's own alerts did with this potential — read off its tracker doc."""
    push = pot.get("push") if isinstance(pot.get("push"), dict) else {}
    held = [h.get("reason") for h in pot.get("held") or [] if isinstance(h, dict) and h.get("reason")]
    rang = push.get("state") == "pushed"
    return {"push_state": "pushed" if rang else None, "at_et": push.get("at_et") if rang else None,
            "held": held[-1] if held else None, "first_seen_et": pot.get("first_seen_et")}


def gg_potentials(pots, gg_reads, *, session_iso, now, at, on_file: dict, seen: set, quotes, lists, muted: bool
                  ) -> tuple:
    """(events, ids present, counts {"joined", "muted"}). `now` = the clock of the Gajjala pass the docs came from: only
    a potential that pass itself read counts. A name that joined mid-session never fires; while `muted` (his first 15
    minutes) nothing fires and nothing is marked present, so a potential still standing after it fires then."""
    events, present = [], set()
    counts = {"joined": 0, "muted": 0}
    by_sym = {str(d["symbol"]).upper(): d for d in gg_reads or [] if isinstance(d, dict) and d.get("symbol")}
    for p in pots or []:
        last = p.get("last") if isinstance(p, dict) else None
        if not isinstance(last, dict) or not p.get("symbol") or p.get("date") != session_iso:
            continue
        kind, setup = last.get("kind"), p.get("setup")
        if kind not in GC.POTENTIAL_KINDS or setup not in GC.SETUPS or not CL.same_pass(last.get("at"), now):
            continue
        if p.get("first_seen_mode") == GS.JOINED_MODE:
            counts["joined"] += 1
            continue
        if muted:
            counts["muted"] += 1
            continue
        sym = str(p["symbol"]).upper()
        _id = CL.event_id(CL.POT, session_iso, sym, setup, kind)
        present.add(_id)
        if _id in on_file or _id in seen:
            continue
        try:
            read = ((by_sym.get(sym) or {}).get("setups") or {}).get(setup) or {}
            events.append(CL.make_event(CL.POT, kind, sym, setup, session_iso=session_iso, now=now, at=at,
                                        board="gajjala", read_src=CL.GAJJALA_READ, lists=lists.get(sym) or {},
                                        frame=p.get("frame"), bar_t=last.get("bar_t"),
                                        plan=CL.plan_from(last.get("trigger"), last.get("stop")),
                                        criteria=read.get("criteria"), facts=None, quote=quotes(sym),
                                        engine_state=last.get("state"), own_route=own_route(p)))
        except Exception as exc:                                # noqa: BLE001
            log.warning("setup watch: potential skipped for %s: %s", sym, type(exc).__name__)
    return events, present, counts


__all__ = ["feed_reason", "next_block", "luk_tags", "luk_members", "gg_members", "member_events", "orh_events",
           "luk_potentials", "gg_potentials", "own_route"]
