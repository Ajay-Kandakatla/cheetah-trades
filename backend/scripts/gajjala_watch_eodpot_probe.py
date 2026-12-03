"""🌙 EOD potentials — the read-only probe (2026-12-02, spec eodpot rev 2 §4 WP probe-docs, §1.6, §5.2).

Ajay 2026-12-02 ~17:45 ET, verbatim: "Can you add a tag or make the potentials to watch list EOD automatically..
Use this space"

For each base session B (the session judged; the 🌙 list is served on the next market session S) and EACH reading of
C.EODPOT_READINGS, with the floor OFF (None) and ON (C.AUTO_MIN_VOLUME = GG K11, by name): the names THE engine keeps
(setup, kind, time, trigger, stop, plan, whether the levels print), the names it leaves out per key, whether 🌆 `intact`
already carries each kept name (`eodwatch.intact_names` on the point-in-time docs, minus 🚫), BOTH volume numbers (scan
row, tracker — each through `auto.volume_of`) and the K11 flips (under the floor by the scan row, at / over it by the
tracker), and the names whose 🪦 step landed on the seat day.

It calls ONLY `eodpot.judge` + `eodpot.select` + `eodwatch.intact_names` + the reads those make (the tracker docs the
judge reads are captured, never read twice for the 🌆 pin) and `auto.broker_gate`. READ-ONLY: no write, no fetch, no
bar read, no network. His own names, his × and the 🌆 guard are NOT replayed (blocked = {}). The 🚫 list is TODAY's.
An unreadable session prints "unreadable", never a guess.
tests/test_gajjala_watch_eodpot_probe_2026_12_02.py pins `run` == judge + select on a fixture.

The api container runs origin/main (no eodpot.py) — run it in a throwaway container with the worktree's backend mounted
read-only (spec §5.2), never during RTH:

  python scripts/gajjala_watch_eodpot_probe.py 2026-11-20 2026-11-25 2026-12-01 2026-12-02 [--json]

Display only. UNMEASURED.
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND = (str(Path(__file__).resolve().parents[1])
           if str(globals().get("__file__") or "").endswith(".py") else None)
if BACKEND and BACKEND not in sys.path and not __package__:
    sys.path[:0] = [BACKEND]

ET = ZoneInfo("America/New_York")
UNREADABLE = "unreadable"
FLOORS = ("off", "on")


@contextmanager
def _floor(value):
    """C.EODPOT_MIN_VOLUME set to `value` for the judge + select of one cell, restored after (the ONE line)."""
    from chart_maps.gajjala_watch import constants as C
    saved = C.EODPOT_MIN_VOLUME
    C.EODPOT_MIN_VOLUME = value
    try:
        yield
    finally:
        C.EODPOT_MIN_VOLUME = saved


@contextmanager
def _captured(seen: list):
    """`auto._tracker_docs` wrapped so each answer the judge reads is kept (store, docs) — restored after."""
    from chart_maps.gajjala_watch import auto as AUTO
    orig = AUTO._tracker_docs

    def wrapper(st, *a, **k):
        res = orig(st, *a, **k)
        seen.append((st, res))
        return res
    AUTO._tracker_docs = wrapper
    try:
        yield
    finally:
        AUTO._tracker_docs = orig


def _vols(sym, sets) -> dict:
    """{scan, tracker, used, source} — each through `auto.volume_of` (the ONE engine); {} without the shared sets."""
    from chart_maps.gajjala_watch import auto as AUTO
    if not isinstance(sets, dict):
        return {}
    srow = (sets.get("scan_by") or {}).get(AUTO._up(sym)) or {}
    srow = srow.get("last") if isinstance(srow, dict) else None
    trackers = sets.get("trackers")
    used, src = AUTO.volume_of(sym, srow, trackers)
    return {"scan": AUTO.volume_of(sym, srow, None)[0], "tracker": AUTO.volume_of(sym, None, trackers)[0],
            "used": used, "source": src}


def _grave_on_seat(tdocs_by_src: dict, s_iso: str) -> list:
    """[{symbol, setup, at_et}] — the docs marked `graveyard_on == S` with a step stamped on the seat day S (the 🪦 step
    of `potential.mark_graveyard`, spec §1.7), sorted. Read from the docs the judge read."""
    from chart_maps.gajjala_watch import newpot as NP
    out = set()
    for docs in tdocs_by_src.values():
        for d in docs or []:
            if not isinstance(d, dict) or not isinstance(d.get("symbol"), str) or d.get("graveyard_on") != s_iso:
                continue
            for e in d.get("state_path") or []:
                t = NP._aware(e.get("at")) if isinstance(e, dict) else None
                if t is not None and t.astimezone(ET).date().isoformat() == s_iso:
                    out.add((d["symbol"].strip().upper(), str(d.get("setup")), t.astimezone(ET).strftime("%H:%M")))
                    break
    return [{"symbol": s, "setup": u, "at_et": a} for s, u, a in sorted(out)]


def _carried(tdocs_by_src: dict, b_iso: str, bk) -> set:
    """{FOLD} 🌆 `intact` can seat from B's point-in-time docs (the §3.2 pin: own path, `graveyard_on == B` out), minus 🚫."""
    from chart_maps.gajjala_watch import eodpot as EP
    from chart_maps.gajjala_watch import eodwatch as EW
    pit = {src: [dict(d, state_path=EP.own_path(d, b_iso)) for d in docs or []
                 if isinstance(d, dict) and d.get("graveyard_on") != b_iso]
           for src, docs in tdocs_by_src.items()}
    names, _n_si = EW.intact_names(pit)
    return {k for k in names if k not in bk}


def _cell(seat, reading, floor, *, stores, bk) -> tuple:
    """(cell dict, tracker docs by source | None, sets | None) — ONE judge + select of THE engine."""
    from chart_maps.gajjala_watch import auto as AUTO
    from chart_maps.gajjala_watch import eodpot as EP
    from chart_maps.gajjala_watch import eodwatch as EW
    seen: list = []
    with _floor(floor), _captured(seen):
        try:
            cands, stats, sets, si_k = EP.judge(seat, stores=stores, reading=reading)
        except EW._Unreadable as exc:            # the engine raises the 🌆 one (imported)
            return {"state": UNREADABLE, "floor": floor, "why": str(exc) or type(exc).__name__}, None, None
        kept, skipped = EP.select(cands, bk=bk, si_k=si_k, blocked_k=set(), sets=sets)
    by_store = {id(st): src for src, st in (stores or {}).items()}
    tdocs = {by_store.get(id(st), str(i)): docs for i, (st, docs) in enumerate(seen)
             if by_store.get(id(st)) in AUTO.read_sources()}
    rows = []
    for c in kept:
        kind, plan = c.get("kind"), c.get("plan")
        rows.append({"symbol": c.get("symbol"), "setup": c.get("setup"), "setups": list(c.get("setups") or []),
                     "kind": kind, "live": c.get("live"), "at_et": c.get("at_et"), "trigger": c.get("trigger"),
                     "stop": c.get("stop"), "plan": plan, "levels_print": bool(EP.shows_levels(kind, plan)),
                     "source": c.get("source")})
    cell = {"state": "ok", "floor": floor, "n_kept": len(rows), "kept": rows,
            "skipped": {k: list(v) for k, v in (skipped or {}).items() if v},
            "stats": {k: v for k, v in (stats or {}).items() if isinstance(v, (int, float, str, type(None)))}}
    return cell, tdocs, sets


def run(base, *, stores=None, readings=None, now=None) -> dict:
    """{base, seat, state, ...} for ONE base session B — every reading × floor off / on through `eodpot.judge` +
    `eodpot.select`. state "unreadable" (with `why`) when B is not a market session, the 🚫 list or the trackers
    cannot be read. Reads only."""
    from catalysts.medical.reaction import next_market_day
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala_watch import auto as AUTO
    from chart_maps.gajjala_watch import colls as CO
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import eodpot as EP
    b = EP._as_date(base)
    if b is None:
        return {"base": str(base), "seat": None, "state": UNREADABLE, "why": "not a date"}
    b_iso = b.isoformat()
    seat = next_market_day(b)
    if GT._prev_market_day(seat) != b:
        return {"base": b_iso, "seat": None, "state": UNREADABLE, "why": "not a market session"}
    s_iso = seat.isoformat()
    stores = stores if stores is not None else AUTO._default_stores()
    bk, bfault = AUTO.broker_gate(stores)
    if bfault:
        return {"base": b_iso, "seat": s_iso, "state": UNREADABLE, "why": "broker list"}
    floor_on = C.AUTO_MIN_VOLUME
    out = {"base": b_iso, "seat": s_iso, "state": "ok", "broker_n": len(bk), "read_sources": list(AUTO.read_sources()),
           "floor_on": floor_on, "reading_built": C.EODPOT_READING, "floor_built": C.EODPOT_MIN_VOLUME, "readings": {}}
    tdocs = None
    for reading in (readings or C.EODPOT_READINGS):
        cells, sets_on = {}, None
        for name, floor in zip(FLOORS, (None, floor_on)):
            cell, td, sets = _cell(seat, reading, floor, stores=stores, bk=bk)
            cells[name] = cell
            tdocs = tdocs if tdocs is not None else td
            if name == FLOORS[1]:
                sets_on = sets
        for name, cell in cells.items():
            if cell["state"] != "ok":
                continue
            for r in cell["kept"]:
                r.update(_vols(r["symbol"], sets_on))
            flips = []
            for sym in cell["skipped"].get("under_floor", []):
                v = _vols(sym, sets_on)
                if v.get("tracker") is not None and v["tracker"] >= floor_on:
                    flips.append([sym, v.get("scan"), v.get("tracker")])
            cell["k11_flips"] = flips
        out["readings"][reading] = cells
    if tdocs is None:
        out.update(state=UNREADABLE, why="trackers")
        return out
    carried = _carried(tdocs, b_iso, bk)
    out["n_docs"] = sum(len(d or []) for d in tdocs.values())
    out["carried_by_eod_intact"] = sorted(carried)
    for cells in out["readings"].values():
        for cell in cells.values():
            if cell["state"] != "ok":
                continue
            for r in cell["kept"]:
                r["carried_by_eod_intact"] = CO.fold(r["symbol"]) in carried
            cell["not_carried"] = [r["symbol"] for r in cell["kept"] if not r["carried_by_eod_intact"]]
    t = now if now is not None else datetime.now(ET)
    out["seat_day_started"] = t.astimezone(ET).date() >= seat
    out["graveyard_on_seat_day"] = _grave_on_seat(tdocs, s_iso)
    return out


def _fmt(x) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:,.0f}" if x >= 1000 else f"{x:g}"
    return str(x)


def _print(out: dict) -> None:
    if out.get("state") != "ok":
        print(f"base {out['base']} → {UNREADABLE} ({out.get('why')})")
        return
    print(f"base {out['base']} → seat {out['seat']} · 🧠 docs {out.get('n_docs')} · 🚫 {out['broker_n']} · "
          f"sources {','.join(out['read_sources'])} · built {out['reading_built']} / floor {out['floor_built']}")
    print(f"  carried by 🌆 intact (point-in-time, minus 🚫): {' '.join(out['carried_by_eod_intact']) or '—'}")
    for reading, cells in out["readings"].items():
        for name, cell in cells.items():
            head = f"  {reading:12s} floor {name:3s}"
            if cell["state"] != "ok":
                print(f"{head} {UNREADABLE} ({cell.get('why')})")
                continue
            print(f"{head} kept {cell['n_kept']} · not carried {' '.join(cell['not_carried']) or '—'} · "
                  f"K11 flips {len(cell['k11_flips'])} {cell['k11_flips'] or ''}")
            for r in cell["kept"]:
                lv = (f"trigger {_fmt(r['trigger'])} stop {_fmt(r['stop'])}" if r["levels_print"]
                      else f"(level-free; stored {_fmt(r['trigger'])}/{_fmt(r['stop'])})")
                print(f"    {r['symbol']:6s} {str(r['setup']):17s} {str(r['kind']):14s} {_fmt(r['at_et']):5s} "
                      f"plan {_fmt(r['plan']):8s} {lv} · vol scan {_fmt(r.get('scan'))} tracker "
                      f"{_fmt(r.get('tracker'))} · 🌆 {'yes' if r['carried_by_eod_intact'] else 'no'}")
            for k, v in cell["skipped"].items():
                print(f"    skipped {k}: {' '.join(v)}")
    g = out["graveyard_on_seat_day"]
    graves = " ".join(f"{r['symbol']}@{r['at_et']}" for r in g) or "—"
    print(f"  🪦 on the seat day: {graves}"
          + ("" if out["seat_day_started"] else " (seat day not started — not knowable yet)"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bases", nargs="+", help="base sessions B (YYYY-MM-DD) — each session judged")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    outs = [run(b) for b in a.bases]
    if a.json:
        print(json.dumps(outs, default=str, sort_keys=True))
    else:
        for o in outs:
            _print(o)
    return 0


if __name__ == "__main__":
    sys.exit(main())
