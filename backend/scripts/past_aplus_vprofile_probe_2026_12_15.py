"""📊 Volume profile on every 🅰️ Past A+ chart — the measurement and the FE fixture (spec aplusvp §4 `be-frames` step 4).

Ajay, verbatim (2026-12-15): "Can I get volume profile in past A+ too please default on on all the charts".

CACHE-ONLY and READ-ONLY: bars come from the 1-minute day cache only (`cache_load`, the 11-29 probe's — never the
provider, never a day-cache write); every Mongo handle the card GET is given sits behind the 11-29 probe's `ReadOnlyColl`
(every write verb raises); the provider's minute fetch is replaced by a guard that COUNTS and RAISES (must print 0).
Run it in a THROWAWAY container (never inside cheetah-market-app-api-1) that mounts this worktree's backend:

  python -m scripts.past_aplus_vprofile_probe_2026_12_15 --measure
      today's 🅰️ cards (`tab.build(GC.PAST_APLUS_SUB)` — Mongo reads only) split Watch-fresh / Watch-stopped / on-demand
      by the card GET's OWN rule (`card_frames._vp_ref` + `frame_stale`, the GG1 threshold by name). Two arms, each
      through the REAL `card_frames.build`:
        Watch arm     — the real now, the real stores read-only, a builder that only counts (a card that needs it is
                        not in this arm);
        on-demand arm — a cached pair (d1, d2) from the 11-29 `pairs_for`, now = the pass-close minute of d2 (asserted to
                        be session d2, else that card is SHORT), an empty Watch coll, `_on_demand_1m` on the counting
                        cache loader.
      Per arm: build ms median / p90 with `CARD_VPROFILE_ON` False vs True (arms interleaved, warm — first call dropped),
      route-body bytes raw / gzip (`rotation.api._scrub` → JSONResponse → gzip), loader calls per GET ON vs OFF (must be
      equal), profiles non-null / null / prev_missing, NaN in body. An arm with no measurable card prints SHORT, records
      no number, and the run exits 2. [C2] every same-session Watch tile that stopped (name, minutes, status) and, per
      stopped name, the real build → `vprofile` null with 0 fetches. [C7] the names whose stored block is "today only".
  python -m scripts.past_aplus_vprofile_probe_2026_12_15 --fixture [--write] [--out PATH]
      {"meta", "watch", "on_demand", "none", "stopped"} = real route bodies: a Watch-path card, a cached-pair card, a
      name with no bars (`vprofile` null), a same-session name that stopped (`vprofile` null, its 1m frame still served).
      Checked (keys, NaN-free, rows <= the engine's row count) before writing; a missing case is omitted and said.

Display only, UNMEASURED: the numbers are latency / bytes of the GET, never a claim about the profile.
"""
from __future__ import annotations

import argparse
import functools
import gzip
import json
import statistics
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.watch_vprofile_probe_2026_11_29 import ReadOnlyColl, _stats, cache_load, cached_day, pairs_for

ET = ZoneInfo("America/New_York")
BUILD_REPEATS = 10                    # MINE — probe-only, never a rule: timed GETs per arm and switch state per card
NONE_SYMBOL = "ZZNOBARS"              # MINE — probe-only: a ticker-shaped name with no stored or cached bars
OUT = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__"
       / "gajjala_card_frames_vprofile_2026_12_15.json")
EXIT_SHORT = 2                        # an arm with no measurable card
EXIT_FIXTURE = 1                      # the fixture check failed (nothing written)
CASES = ("watch", "on_demand", "none", "stopped")


# ── guards ─────────────────────────────────────────────────────────────────────────────────────────────────────────
class ProviderGuard:
    """Replaces `daytrading.data._fetch_massive_minute` with a counter that RAISES (the probe never reaches the
    provider). `calls` must stay 0. `restore()` puts the real function back."""

    def __init__(self):
        from daytrading import data as dt_data
        self._mod, self._real, self.calls = dt_data, dt_data._fetch_massive_minute, 0

        def refuse(*a, **k):
            self.calls += 1
            raise RuntimeError("probe is cache-only: the provider minute fetch was refused")
        dt_data._fetch_massive_minute = refuse

    def restore(self):
        self._mod._fetch_massive_minute = self._real


class CountingLoad:
    """`cache_load` (the 11-29 probe's cache-only loader) that counts its calls."""

    def __init__(self, load=cache_load):
        self._load, self.calls = load, 0

    def __call__(self, sym, day, force=False, **kw):
        self.calls += 1
        return self._load(sym, day, force=force, **kw)


class CountingFetch:
    """The Watch arm's 4th `stores` element: counts and returns nothing (a card that needs it is not in this arm)."""

    def __init__(self):
        self.calls = 0

    def __call__(self, sym, session, now):
        self.calls += 1
        return None, None


class EmptyColl:
    """A read-only Watch tiles stand-in with no doc (the on-demand arm)."""

    def find_one(self, *a, **k):
        return None

    def find(self, *a, **k):
        return []


# ── the world ──────────────────────────────────────────────────────────────────────────────────────────────────────
def real_world() -> dict:
    """The real GG5 / GG1 stores and the Watch tiles coll, each READ collection behind `ReadOnlyColl`."""
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    from chart_maps.gajjala_watch import colls as WCOLLS
    s5 = ST.GajjalaStore({ST.READS: ReadOnlyColl(ST.default().coll(ST.READS))})
    s1 = ST.GajjalaStore({ST.READS: ReadOnlyColl(ST.for_variant(V.GG1).coll(ST.READS))}, variant=V.GG1, shared=s5)
    tiles = (WCOLLS.colls() or {}).get("tiles")
    if tiles is None:
        raise SystemExit("no database")
    return {"g5": s5, "g1": s1, "tiles": ReadOnlyColl(tiles)}


def today_cards(now) -> list:
    """Today's 🅰️ Past A+ cards (the board GET's own build — Mongo reads only), in board order."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import tab as GT
    out = GT.build(GC.PAST_APLUS_SUB, now=now)
    return [t["symbol"] for t in out.get("tiles") or [] if isinstance(t, dict) and isinstance(t.get("symbol"), str)]


def stopped_of(doc, session, now) -> bool:
    """THE card GET's rule: a same-session Watch block whose stamp is unreadable or older than the GG1 threshold at
    `card_frames._vp_ref` → stopped (never drawn)."""
    from chart_maps.gajjala import card_frames as CF
    from chart_maps.gajjala import variant as V
    from chart_maps.gajjala_watch import payload as PL
    stamp, _tapped = PL._vp_stamp(doc)
    return PL._to_et(stamp) is None or CF.frame_stale(stamp, CF._vp_ref(session, now), True, V.GG1)


def minutes_since(doc, session, now):
    from chart_maps.gajjala import card_frames as CF
    from chart_maps.gajjala_watch import payload as PL
    stamp, _tapped = PL._vp_stamp(doc)
    et = PL._to_et(stamp)
    return None if et is None else round((CF._vp_ref(session, now) - et).total_seconds() / 60, 1)


def classify(tiles, names, session, now) -> dict:
    """{sym: 'fresh' | 'stopped' | 'on_demand'} — the 1m source the card GET would pick (ONE find_one per name, the
    GET's own projection). A same-session tile with 1m bars → fresh / stopped; anything else → on_demand."""
    from chart_maps.gajjala import card_frames as CF
    out = {}
    for sym in names:
        doc = tiles.find_one({"_id": sym}, CF._watch_projection())
        if (isinstance(doc, dict) and doc.get("session") == session.isoformat()
                and CF._tile_1m(doc.get("frames")) is not None):
            out[sym] = "stopped" if stopped_of(doc, session, now) else "fresh"
        else:
            out[sym] = "on_demand"
    return out


def session_tiles(tiles, session, now) -> list:
    """Every same-session Watch tile: (sym, stopped, minutes, status, prev_missing). ONE find."""
    from chart_maps.gajjala_watch import vprofile as VP
    proj = {"loaded_at": 1, "at": 1, "status": 1, "session": 1, VP.AT_KEY: 1, VP.TO_KEY: 1,
            f"{VP.TILE_KEY}.to_et": 1, f"{VP.TILE_KEY}.prev_missing": 1}
    rows = []
    for d in tiles.find({"session": session.isoformat()}, proj):
        if not isinstance(d, dict) or not isinstance(d.get("_id"), str):
            continue
        blk = d.get(VP.TILE_KEY) if isinstance(d.get(VP.TILE_KEY), dict) else {}
        rows.append((d["_id"], stopped_of(d, session, now), minutes_since(d, session, now), d.get("status"),
                     blk.get("prev_missing") is True))
    return sorted(rows)


# ── one GET ────────────────────────────────────────────────────────────────────────────────────────────────────────
def route_body(out: dict) -> tuple:
    """(raw, gzip) of the route's body (`_scrub` → JSONResponse, the api's own serializer)."""
    from fastapi.responses import JSONResponse
    from rotation.api import _scrub
    raw = bytes(JSONResponse(_scrub(out)).body)
    return raw, gzip.compress(raw)


def card_get(sym, now, stores, *, on: bool) -> dict:
    """THE card GET (`card_frames.build`) with `CARD_VPROFILE_ON` = on for this call only."""
    from chart_maps.gajjala import card_frames as CF
    saved = CF.CARD_VPROFILE_ON
    CF.CARD_VPROFILE_ON = on
    try:
        return CF.build(sym, now, stores=stores)
    finally:
        CF.CARD_VPROFILE_ON = saved


def close_minute(d2: date) -> datetime:
    """The pass-close minute of session d2 (GC.PASS_CLOSE_ET through `tab._close_et`)."""
    from chart_maps.gajjala import tab as GT
    return datetime.combine(d2, GT._close_et(), tzinfo=ET)


def on_demand_now(kind, d2, session, now):
    """`now` for a cached pair: the real now when d2 is today's session, else the pass-close minute of d2. None when
    that clock is not session d2 (the card is SHORT)."""
    from chart_maps.gajjala import tab as GT
    t = min(now, close_minute(d2)) if (kind == "real" and d2 == session) else close_minute(d2)
    return t if GT.session_for(t)[0] == d2 else None


# ── an arm ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def measure_arm(label, plan, *, repeats=BUILD_REPEATS, out=print) -> bool:
    """plan = [(sym, now, stores_factory)] where stores_factory() → (stores, counter with `.calls`). Prints the arm's
    lines; False (SHORT, no number) when the plan is empty."""
    if not plan:
        out(f"[{label}] SHORT: no measurable card — no number recorded")
        return False
    ms = {False: [], True: []}
    raw = {False: [], True: []}
    gz = {False: [], True: []}
    loads = {False: [], True: []}
    nn = nul = pm = 0
    nan = False
    for sym, now, factory in plan:
        for on in (False, True):                               # one untimed warm-up per state (dropped)
            st, _c = factory()
            card_get(sym, now, st, on=on)
        for on in (False, True):                               # bytes + loader calls per GET
            st, c = factory()
            before = c.calls
            o = card_get(sym, now, st, on=on)
            loads[on].append(c.calls - before)
            r, g = route_body(o)
            raw[on].append(len(r))
            gz[on].append(len(g))
            nan = nan or (b"NaN" in r)
            if on:
                vp = o.get("vprofile")
                if vp is None:
                    nul += 1
                else:
                    nn += 1
                    pm += 1 if vp.get("prev_missing") is True else 0
        for _ in range(repeats):                               # the states interleaved — no drift between them
            for on in (False, True):
                st, _c = factory()
                t0 = time.perf_counter()
                card_get(sym, now, st, on=on)
                ms[on].append((time.perf_counter() - t0) * 1000)
    n = len(plan)
    out(f"[{label}] cards {n} · GETs timed per state {len(ms[True])}")
    out(f"[{label}] build ms OFF {_stats(ms[False])}")
    out(f"[{label}] build ms ON  {_stats(ms[True])}")
    out(f"[{label}] added ms median {statistics.median(ms[True]) - statistics.median(ms[False]):+.2f}")
    out(f"[{label}] bytes raw median OFF {statistics.median(raw[False]):,.0f} · ON {statistics.median(raw[True]):,.0f} · "
        f"added {statistics.median([b - a for a, b in zip(raw[False], raw[True])]):+,.0f}")
    out(f"[{label}] bytes gzip median OFF {statistics.median(gz[False]):,.0f} · ON {statistics.median(gz[True]):,.0f} · "
        f"added {statistics.median([b - a for a, b in zip(gz[False], gz[True])]):+,.0f}")
    out(f"[{label}] loader calls per GET OFF {loads[False]} · ON {loads[True]} · equal {loads[False] == loads[True]}")
    out(f"[{label}] profiles non-null {nn} · null {nul} · prev_missing {pm} · NaN in body {nan}")
    return True


def watch_plan(world, syms, now):
    def factory():
        c = CountingFetch()
        return (world["g5"], world["g1"], world["tiles"], c), c
    return [(s, now, factory) for s in syms]


def on_demand_plan(world, syms, session, now, *, get_day=cached_day, load=cache_load, out=print):
    """[(sym, now_d2, factory)] for every on-demand card with a cached pair whose clock is session d2."""
    pairs = pairs_for(syms, session, get_day)
    plan, short = [], []
    for sym in syms:
        kind, d1, d2 = pairs[sym]
        t = on_demand_now(kind, d2, session, now) if kind != "missing" else None
        if t is None:
            short.append(sym)
            continue

        def factory(t=t):
            from chart_maps.gajjala import card_frames as CF
            ld = CountingLoad(load)
            return (world["g5"], world["g1"], EmptyColl(), functools.partial(CF._on_demand_1m, load_day=ld)), ld
        plan.append((sym, t, factory))
        out(f"[on-demand] {sym}: pair {kind} {d1} → {d2} · now {t.isoformat()}")
    if short:
        out(f"[on-demand] SHORT cards (no cached pair / clock not session d2): {', '.join(short)}")
    return plan


# ── --measure ──────────────────────────────────────────────────────────────────────────────────────────────────────
def measure(now, *, world=None, cards=None, get_day=cached_day, load=cache_load, repeats=BUILD_REPEATS,
            out=print) -> int:
    from chart_maps.gajjala import tab as GT
    world = world if world is not None else real_world()
    session, _is_today, in_window = GT.session_for(now)
    names = list(cards) if cards is not None else today_cards(now)
    kinds = classify(world["tiles"], names, session, now)
    by = {k: [s for s in names if kinds[s] == k] for k in ("fresh", "stopped", "on_demand")}
    out(f"now {now.isoformat()} · session {session} · in_window {in_window} · cards {len(names)}")
    out(f"cards: Watch-fresh {len(by['fresh'])} {by['fresh']} · Watch-stopped {len(by['stopped'])} {by['stopped']} · "
        f"on-demand {len(by['on_demand'])} {by['on_demand']}")
    rows = session_tiles(world["tiles"], session, now)
    stopped = [r for r in rows if r[1]]
    out(f"same-session Watch tiles {len(rows)} · stopped {len(stopped)}")
    for sym, _s, mins, status, _pm in stopped:
        st, c = watch_plan(world, [sym], now)[0][2]()
        o = card_get(sym, now, st, on=True)
        out(f"  stopped {sym}: {mins} min · status {status} · vprofile null {o.get('vprofile') is None} · "
            f"fetch calls {c.calls} · 1m bars {len(((o.get('frames') or [{}] * 3)[2].get('tile') or {}).get('bars') or [])}")
    out(f"prev_missing (today only) blocks: {[r[0] for r in rows if r[4]]}")
    ok_w = measure_arm("watch", watch_plan(world, by["fresh"], now), repeats=repeats, out=out)
    ok_o = measure_arm("on-demand", on_demand_plan(world, by["on_demand"], session, now, get_day=get_day, load=load,
                                                   out=out), repeats=repeats, out=out)
    return 0 if ok_w and ok_o else EXIT_SHORT


# ── --fixture ──────────────────────────────────────────────────────────────────────────────────────────────────────
def fixture_check(fx: dict) -> list:
    """Problems of a fixture dict (empty = good): every present case is a route body with `vprofile` as its LAST key;
    watch / on_demand → a served block (exactly the served keys, rows within the engine's row count, never stale);
    none / stopped → null; stopped keeps its 1m bars; no NaN anywhere; `meta` present."""
    from chart_maps.gajjala_watch import vprofile as VP
    from orderflow import tape as TP
    bad = []
    if not isinstance(fx.get("meta"), dict):
        bad.append("meta missing")
    try:
        json.dumps(fx, allow_nan=False)
    except ValueError:
        bad.append("NaN in the fixture")
    for case in CASES:
        p = fx.get(case)
        if p is None:
            continue
        if not isinstance(p, dict) or p.get("state") != "ok" or not p or list(p)[-1] != "vprofile":
            bad.append(f"{case}: not an ok body ending in vprofile")
            continue
        vp = p["vprofile"]
        if case in ("watch", "on_demand"):
            if not isinstance(vp, dict) or tuple(vp) != VP.SERVED_KEYS:
                bad.append(f"{case}: vprofile keys")
                continue
            if not 1 <= len(vp.get("rows") or []) <= TP.PROFILE_BUCKETS:
                bad.append(f"{case}: rows out of range")
            if vp.get("stale") is not False:
                bad.append(f"{case}: stale")
        elif vp is not None:
            bad.append(f"{case}: vprofile should be null")
        if case == "stopped":
            f1 = (p.get("frames") or [{}, {}, {}])[2]
            if not ((f1.get("tile") or {}).get("bars")):
                bad.append("stopped: its 1m frame lost its bars")
    return bad


def fixture(now, *, world=None, cards=None, get_day=cached_day, load=cache_load, out=print) -> dict:
    from chart_maps.gajjala import tab as GT
    world = world if world is not None else real_world()
    session, _is_today, _in_window = GT.session_for(now)
    names = list(cards) if cards is not None else today_cards(now)
    kinds = classify(world["tiles"], names, session, now)
    picked, omitted = {}, []

    def first_ok(cands, now_of, factory_of, want_null):
        for sym in cands:
            t = now_of(sym)
            if t is None:
                continue
            st, _c = factory_of(sym)
            o = card_get(sym, t, st, on=True)
            if o.get("state") == "ok" and ((o.get("vprofile") is None) == want_null):
                return sym, t, o
        return None
    got = first_ok([s for s in names if kinds[s] == "fresh"], lambda s: now,
                   lambda s: watch_plan(world, [s], now)[0][2](), False)
    if got:
        picked["watch"] = got
    plan = {s: (t, f) for s, t, f in on_demand_plan(world, [s for s in names if kinds[s] == "on_demand"], session,
                                                    now, get_day=get_day, load=load, out=out)}
    got = first_ok(list(plan), lambda s: plan[s][0], lambda s: plan[s][1](), False)
    if got:
        picked["on_demand"] = got
    if not get_day(NONE_SYMBOL, session):
        def none_factory(_s):
            from chart_maps.gajjala import card_frames as CF
            ld = CountingLoad(load)
            return (world["g5"], world["g1"], EmptyColl(), functools.partial(CF._on_demand_1m, load_day=ld)), ld
        got = first_ok([NONE_SYMBOL], lambda s: now, none_factory, True)
        if got:
            picked["none"] = got
    stopped = [r[0] for r in session_tiles(world["tiles"], session, now) if r[1]]
    got = first_ok(stopped, lambda s: now, lambda s: watch_plan(world, [s], now)[0][2](), True)
    if got:
        picked["stopped"] = got
    for case in CASES:
        if case not in picked:
            omitted.append(case)
    fx = {"meta": {"spec": "aplusvp 2026-12-15", "probe": "scripts.past_aplus_vprofile_probe_2026_12_15",
                   "written_at": now.isoformat(), "session": session.isoformat(),
                   "cases": {c: {"symbol": s, "now": t.isoformat()} for c, (s, t, _o) in picked.items()},
                   "omitted": omitted}}
    for c in CASES:
        if c in picked:
            fx[c] = json.loads(route_body(picked[c][2])[0])     # the route's own body, key order kept
    if omitted:
        out(f"fixture: omitted (no such card right now): {', '.join(omitted)}")
    return fx


# ── main ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, *, now=None, world=None, cards=None, get_day=cached_day, load=cache_load) -> int:
    sys.dont_write_bytecode = True
    ap = argparse.ArgumentParser(prog="scripts.past_aplus_vprofile_probe_2026_12_15", description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--measure", action="store_true")
    g.add_argument("--fixture", action="store_true")
    ap.add_argument("--write", action="store_true", help="with --fixture: write the JSON the FE tests read")
    ap.add_argument("--out", default=str(OUT), help="with --fixture --write: the output path")
    args = ap.parse_args(argv)
    now = now or datetime.now(ET)
    guard = ProviderGuard()
    try:
        if args.measure:
            rc = measure(now, world=world, cards=cards, get_day=get_day, load=load)
        else:
            fx = fixture(now, world=world, cards=cards, get_day=get_day, load=load)
            bad = fixture_check(fx)
            for c in CASES:
                p = fx.get(c)
                vp = (p or {}).get("vprofile")
                print(c, (fx["meta"]["cases"].get(c) or {}).get("symbol"), "vprofile",
                      None if vp is None else f"{len(vp['rows'])} rows · {vp['from_et']} → {vp['to_et']} · as_of {vp['as_of']}"
                      f" · prev_missing {vp['prev_missing']}")
            if bad:
                print("FIXTURE PROBLEMS:", *bad, sep="\n  ")
                rc = EXIT_FIXTURE
            else:
                if args.write:
                    Path(args.out).write_text(json.dumps(fx, ensure_ascii=False, allow_nan=False) + "\n",
                                              encoding="utf-8")
                    print("wrote", args.out)
                rc = 0
    finally:
        print(f"provider calls {guard.calls}")
        guard.restore()
    return rc


if __name__ == "__main__":
    sys.exit(main())
