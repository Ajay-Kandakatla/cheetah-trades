"""🔔 The setup watch — one run after a Luk cron pass (spec §3.0 / §3.3 / §3.6, 2026-12-30).

ORDER. mode off → nothing is touched. Then: the run doc and the events on file (a fault → nothing is written) → the
sources, each on its own → per feed: read? baseline? → events → every claim (confirmed first) → list tags → the run doc
→ the sends, last → settle. Only a claim that returned True can be sent; a crash after a claim means never sent and
never retried. The age is read AGAIN on the wall clock right before each send (`_too_old`): past the limit by then → the
event is settled "held: too old at send (N s)", never sent, never retried. A claim that is not known to have landed keeps its name out of `seen`, so the next run tries again.

THE ONE SENDER is `gajjala.alerts._default_send(owner, payload, LUK)`, reached only in "notify" and only for an event
whose `why_not` is empty. No orders, no provider call, nothing written outside its own collection. Never raises.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as GS
from chart_maps.luk.variant import LUK

from . import classify as CL
from . import compose as CO
from . import constants as WC
from . import sources as SRC
from . import store as SWS
from . import transitions as TR

log = logging.getLogger("chart_maps.setup_watch.run")

SCHEMA = 1
HELD = "held"                                         # claimed, then too old when its turn to be sent came
HELD_TEXT = "held: too old at send ({age})"


def _wall() -> datetime:
    return datetime.now(timezone.utc)


def _clock_of(wall) -> datetime:
    if callable(wall):
        return wall()
    return wall if isinstance(wall, datetime) else _wall()


def _through(docs) -> Optional[str]:
    """"HH:MM" of the latest closed bar the pass read (1-minute, else 5-minute)."""
    for key in ("as_of_bar_t1", "as_of_bar_t5"):
        stamps = [d[key] for d in docs or [] if isinstance(d.get(key), str)]
        if stamps:
            return CO.bar_hhmm(max(stamps))
    return None


def _lists_of(tags: dict, docs, board, clock: str) -> dict:
    """{SYM: {tag: "HH:MM"}} — every list each name is on now; a Luk read on no screen = the board tag."""
    out = {s: {t: clock for t in ts} for s, ts in tags.items()}
    for d in docs or []:
        if d.get("symbol"):
            out.setdefault(str(d["symbol"]).upper(), {TR.LUK_BOARD_TAG: clock})
    for s in board or ():
        out.setdefault(s, {})[TR.GAJJALA_TAG] = clock
    return out


def _sends_on_file(on_file: dict) -> dict:
    """{SYM: [the stamps of its claimed sends this session]}. A held one never went out."""
    out: dict = {}
    for e in on_file.values():
        if isinstance(e.get("push"), dict) and e["push"].get("state") != HELD:
            out.setdefault(str(e.get("symbol") or "").upper(), []).append(e["push"].get("at"))
    return out


def _order(ev: dict) -> tuple:
    return (0 if f"{ev['family']}:{ev['state']}" == WC.CONFIRMED else 1, str(ev.get("bar_t") or "9999"), ev["symbol"],
            ev["_id"])


def _feeds_of(ev: dict) -> list:
    """[(feed, the key its `seen` holds)] of an event."""
    if ev["family"] == CL.MEM:
        return [({"luk": "luk_list", "gajjala": "gg_list"}[b], ev["symbol"]) for b in ev["new_on"]]
    return [("gg_potentials" if ev["board"] == "gajjala" else "luk_setups", ev["_id"])]


def after_pass(st, now, session, *, rows, elapsed, gg=None, coll=None, send=None, owner=None, boot=None,
               wall=None) -> dict:
    """One run. `st` = the pass's LukStore, `rows` = its snapshot rows, `elapsed()` = seconds since it started; `gg`,
    `coll`, `send(owner, payload)`, `owner`, `boot`, `wall` are the test seams. -> a small summary; never raises."""
    out: dict = {"ran": False, "why": None}
    if WC.mode() == "off":
        out["why"] = "off"
        return out
    try:
        return _run(st, now, session, rows=rows, elapsed=elapsed, gg=gg, coll=coll, send=send, owner=owner, boot=boot,
                    wall=wall, out=out)
    except Exception as exc:                                    # noqa: BLE001 — the pass never sees a fault of this one
        log.warning("setup watch: run failed: %s", type(exc).__name__)
        out["why"] = f"error: {type(exc).__name__}"
        return out


def _run(st, now, session, *, rows, elapsed: Callable, gg, coll, send, owner, boot, wall, out: dict) -> dict:
    started = float(elapsed())
    c = coll if coll is not None else SWS.handle()
    if c is None:
        out["why"] = "no store"
        return out
    iso = CL._iso(session)
    ok, prev = SWS.read_run(c, iso)
    on_file = SWS.on_file(c, iso) if ok else None
    if on_file is None:
        out["why"] = "store fault"
        return out
    prev = prev if isinstance(prev, dict) else None
    if prev is not None and CL.newer(prev.get("at"), now):
        out["why"] = "an older pass"
        return out
    if prev is not None and CL.same_pass(prev.get("at"), now):
        out["why"] = "this pass is already recorded"
        return out
    if prev is None:
        SWS.ensure_indexes(c)
    boot = boot if boot is not None else SRC.boot_token()
    boot_changed = prev is not None and prev.get("boot") != boot
    wall_now = _clock_of(wall)
    problems = list(WC.problems())

    # ── the sources, each on its own ─────────────────────────────────────────────────────────────────────────
    luk_on, gg_on = "luk" in WC.BOARDS, "gajjala" in WC.BOARDS
    docs = SRC.luk_docs(st, session, now) if luk_on else None
    screens = SRC.luk_screens(st, session, now) if luk_on else None
    try:
        G = SRC.gajjala(gg if gg is not None else GS.default(), session)     # read for the 15-minute hold on any setting
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: gajjala store failed: %s", type(exc).__name__)
        G = {"at": None, "list": None, "pots": None, "problem": "Gajjala's store not read"}
    luk_m = TR.luk_members(screens) if screens else ({}, set())
    gg_m = TR.gg_members(G["list"], iso)
    if luk_on and not docs:
        problems.append("Luk's reads not read")
    if luk_on and not (luk_m[0] or luk_m[1]):
        problems.append("Luk's lists not read")
    if G["problem"]:
        problems.append(G["problem"])

    # ── per feed: read? baseline? ────────────────────────────────────────────────────────────────────────────
    blocks = {k: v for k, v in ((prev or {}).get("feeds") or {}).items() if isinstance(v, dict)}
    src_at = {"luk_setups": now, "luk_list": now, "gg_list": G["at"], "gg_potentials": G["at"]}
    have = {"luk_setups": bool(docs), "luk_list": bool(luk_m[0] or luk_m[1]), "gg_list": gg_on and bool(gg_m[0]),
            "gg_potentials": gg_on and G["pots"] is not None}
    read = {f for f in have if have[f] and src_at[f] is not None
            and CL.newer(src_at[f], (blocks.get(f) or {}).get("last_at"))}
    reasons = {f: TR.feed_reason(blocks.get(f), src_at=src_at[f], boot_changed=boot_changed) for f in read}

    def seen(feed: str) -> set:
        return set((blocks.get(feed) or {}).get("seen") or ())

    # ── the events ───────────────────────────────────────────────────────────────────────────────────────────
    at = CL.utc(now) + timedelta(seconds=float(elapsed()))
    quotes = SRC.quotes_of(rows)
    lists = _lists_of(TR.luk_tags(screens), docs, gg_m[0], CL.hhmm(now))
    common = {"session_iso": iso, "at": at, "on_file": on_file, "quotes": quotes, "lists": lists}
    events: list = []
    adds: list = []
    present: dict = {f: set() for f in have}
    counts = {"read_n": len(docs or []), "new": {}, "dup": 0, "write_failed": 0, "sent": 0, "joined": 0, "muted": 0,
              "not_aplus": {k: 0 for k in TR.NOT_APLUS_KEYS}}
    if "luk_setups" in read:
        base = reasons["luk_setups"] is not None
        evs, n, forming = TR.orh_events(docs, now=now, seen=seen("luk_setups"), baseline=base, **common)
        pots, ids = TR.luk_potentials(docs, now=now, seen=seen("luk_setups"), **common)
        events += evs + ([] if base else pots)
        present["luk_setups"] = forming | ids
        counts["dup"] += n["dup"] + (0 if base else len(ids) - len(pots))
        counts["not_aplus"] = n["not_aplus"]
    if "gg_potentials" in read:
        base = reasons["gg_potentials"] is not None
        muted = not base and PT.window_reason(CL.et(now), session) == "muted"
        pots, ids, n = TR.gg_potentials(G["pots"], G["list"], now=G["at"], seen=seen("gg_potentials"), muted=muted,
                                        **common)
        events += [] if base else pots
        present["gg_potentials"] = ids
        counts["dup"] += 0 if base else len(ids) - len(pots)
        counts["joined"], counts["muted"] = n["joined"], n["muted"]
    luk_in, gg_in = "luk_list" in read, "gg_list" in read
    if luk_in or gg_in:
        mem, adds = TR.member_events(luk_m if luk_in else None, gg_m if gg_in else None, blocks, reasons, on_file,
                                     session_iso=iso, now=now, at=at, snapshot_at=now if luk_in else G["at"])
        events += mem
        if luk_in:
            present["luk_list"] = set(luk_m[0]) | (luk_m[1] if reasons["luk_list"] else set())
        if gg_in:
            present["gg_list"] = set(gg_m[0])

    # ── every claim, confirmed first ─────────────────────────────────────────────────────────────────────────
    sent = _sends_on_file(on_file)
    queue: list = []
    unknown: set = set()
    on_gg = None if not gg_m[0] else gg_m[0]
    for ev in sorted(events, key=_order):
        try:
            sym = ev["symbol"]
            ev["why_not"] = CL.why_not(ev, now=now, wall=wall_now, session=session, elapsed_sec=float(elapsed()),
                                       on_gajjala=None if on_gg is None else sym in on_gg, sent=sent.get(sym) or [])
            ev["draft"] = CO.compose(ev)
            ring = ev["why_not"] == []
            stamp = CL.iso_sec(now)
            ev["push"] = {"state": "claimed", "at": stamp} if ring else None
            ev["at"] = CL.utc(wall_now)
            landed = SWS.claim(c, ev["_id"], ev)
        except Exception as exc:                                # noqa: BLE001 — one bad name never stops the rest
            log.warning("setup watch: event skipped for %s: %s", ev.get("_id"), type(exc).__name__)
            landed, ring = None, False
        if landed is None:
            counts["write_failed"] += 1
            unknown.update(_feeds_of(ev))
        elif landed is False:
            counts["dup"] += 1
        else:
            key = f"{ev['family']}:{ev['state']}"
            counts["new"][key] = counts["new"].get(key, 0) + 1
            if ring:
                sent.setdefault(sym, []).append(stamp)
                queue.append(ev)
    for _id, tag in adds:
        SWS.add_list(c, _id, tag, CL.hhmm(now))

    # ── the run doc, then the sends ──────────────────────────────────────────────────────────────────────────
    feeds = dict(blocks)
    for f in read:
        keep = present[f] - {k for feed, k in unknown if feed == f}
        feeds[f] = TR.next_block(blocks.get(f), src_at=src_at[f], now=now, reason=reasons[f], present=keep,
                                 **({"unscreened": luk_m[1]} if f == "luk_list" else {}))
    doc = {"_id": SWS.run_id(iso), "rec": SWS.RUN, "schema": SCHEMA, "date": iso, "at": CL.utc(now), "mode": WC.mode(),
           "boot": boot, "feeds": feeds, "bars_through_et": _through(docs) or (prev or {}).get("bars_through_et"),
           "counts": counts, "problems": problems, "wall_ms": int(round((float(elapsed()) - started) * 1000))}
    written = SWS.write_run(c, doc)
    for ev in queue:
        counts["sent"] += _send_one(c, ev, send, owner, wall)
    if queue and written:
        SWS.write_run(c, doc)                                   # the count of what was sent; the baselines are the same
    out.update(ran=True, counts=counts, problems=problems, reasons=reasons, run_written=written)
    return out


def _too_old(ev: dict, wall) -> Optional[str]:
    """None when the event may still go out by the clock read NOW, else the words it is held with. The one age rule of
    the claim (`classify.timing_of`: the chosen limit and the engine's own); no limit, or an unreadable age → held."""
    bar = CL.utc(GA.bar_close_et(ev.get("bar_t")))
    at = CL.utc(_clock_of(wall))
    lag = None if bar is None or at is None else (at - bar).total_seconds()
    if CL.timing_of(ev["state"], lag_sec=lag, qstate="confirmed") == "within_limit":
        return None
    return HELD_TEXT.format(age="age unknown" if lag is None else f"{lag:.0f} s")


def _send_one(c, ev: dict, send, owner, wall) -> int:
    """One claimed event → its age read again → the existing sender → settled as luk.alerts.run_pass does. -> 1 when a
    device took it. Everything slow (the sender, the owner) is looked up BEFORE the clock is read."""
    push = dict(ev["push"])
    try:
        fire = send if send is not None else (lambda o, p: GA._default_send(o, p, LUK))
        to = owner or GA._owner()
        held = _too_old(ev, wall)
        if held:
            SWS.settle(c, ev["_id"], dict(push, state=HELD, reason=held))
            return 0
        res = fire(to, ev["draft"]) or {}
        n, targets = int(res.get("sent") or 0), int(res.get("total_targets") or 0)
        push["state"] = "pushed" if n > 0 else ("no_target" if targets == 0 else "failed")
        push["result"] = {k: res.get(k) for k in ("sent", "failed", "total_targets", "skipped")}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: send failed for %s: %s", ev["_id"], type(exc).__name__)
        push["state"], push["result"] = "failed", {"error": type(exc).__name__}
    SWS.settle(c, ev["_id"], push)
    return 1 if push["state"] == "pushed" else 0
