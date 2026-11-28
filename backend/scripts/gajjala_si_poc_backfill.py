"""🎯 POC tracker — plan, fill, re-read the stats and check the engine's rounding (2026-11-28, SPEC sipoc rev 2 §4.2, WP
be-track).

Ajay 2026-11-28, verbatim: "Create a new tab for POC and track it please.. Just to check if POC is actually working
out... Track them on the SI tab stocks only.."

    python -m scripts.gajjala_si_poc_backfill --plan [--from D] [--to D]
    python -m scripts.gajjala_si_poc_backfill --max-loads N [--dry] [--from D] [--to D] [--force]
    python -m scripts.gajjala_si_poc_backfill --stats-only [--window rth|ext] [--donor-shift K] [--write]
    python -m scripts.gajjala_si_poc_backfill --rounding-check [--from D] [--to D]

--plan            per session: names tracked / terminal facts on file / facts wanted, and the outside-call bound
                  (one 1-minute load a wanted fact + up to three split lookups) vs N (--max-loads, else the night's
                  cap). No write, no loader.
load run          --max-loads N is REQUIRED (exit 2 without) and is the run's whole budget; refuses 09:30–16:00 ET
                  (exit 3). Walks every fact session oldest first, prints one JSON line a session, a total, then the
                  scoreboard. --dry writes nothing (the scoreboard is built from what the run read). --force re-reads
                  terminal facts (after a PRIMARY_WINDOW flip, HIS CALL 1). A write that did not land → exit 4 after
                  the JSON (the run is not done); any other fault — a session read, a session that raised, the cards
                  read, the scoreboard read (`stats_error`) → exit 5 after the JSON. Exit 0 means every fault list
                  was empty and the scoreboard printed.
--stats-only      re-reads the stored facts and prints the scoreboard; --window / --donor-shift print a variant and
                  NEVER store it; --write stores the default only (a write that did not land → exit 4).
--rounding-check  the cached 1-minute days only (no provider, no write): the engine's raw print vs the cents feed,
                  on each side of the $1 line — one JSON line [C9].
Every form walks the cohort only — the 🏁 days from si_poc.COHORT_START on [Ajay 11-28 cohort]: a --from before it
reads no earlier 🏁 day (the plan, the load run, the scoreboard and the rounding check all go through si_poc's ONE
cohort filter). Index read fault → exit 1. Imports si_poc only. Not advice.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timezone

log = logging.getLogger("scripts.gajjala_si_poc_backfill")


def in_rth(now) -> bool:
    """True when `now` is between the regular open and close, ET."""
    from zoneinfo import ZoneInfo
    from daytrading.data import ET_RTH_CLOSE, ET_RTH_OPEN
    t = now.astimezone(ZoneInfo("America/New_York")).time()
    return ET_RTH_OPEN <= t < ET_RTH_CLOSE


def _P():
    from chart_maps.gajjala import si_poc as P
    return P


def sessions(st, now, *, start=None, end=None) -> list:
    """The fact sessions (ISO, ascending) that have ended, inside [start, end]. RAISES ReadFault on an index fault."""
    P = _P()
    out = P.fact_days(P.SIT.index_dates(st), now)
    return [x for x in out if (not start or x >= start) and (not end or x <= end)
            and P.SIT._ended(date.fromisoformat(x), now)]


def plan(st, now, *, isos, cap) -> dict:
    """Reads only. RAISES ReadFault on an index / session read fault."""
    P = _P()
    have = P.SIT.index_dates(st)
    cache: dict = {}
    names: set = set()
    out = {"sessions": [], "wanted": 0, "bound": 0, "cap": cap, "over_cap": False}
    for iso in isos:
        d = date.fromisoformat(iso)
        cur = P.SIT.state_read(st, P.STATE_FMT.format(date=iso))
        if cur is None:
            raise P.SIT.ReadFault(P.STATE_FMT.format(date=iso))
        facts = P._facts_of(cur)
        syms = P.tracked(st, d, index=have, cache=cache)
        terminal = sum(1 for s in syms if P._terminal(facts.get(s)))
        wanted = [s for s in syms if not P._terminal(facts.get(s))]
        names.update(wanted)
        out["sessions"].append({"session": iso, "tracked": len(syms), "terminal": terminal, "wanted": len(wanted)})
        out["wanted"] += len(wanted)
    out["bound"] = out["wanted"] * 3 + len(names)
    out["over_cap"] = out["bound"] > cap
    return out


def _write_faults(faults) -> list:
    return [f for f in faults or [] if isinstance(f, str) and f.startswith("write:")]


def _score(doc) -> dict:
    return {"scoreboard": doc.get("scoreboard"), "n_units": doc.get("n_units"), "through": doc.get("through"),
            "window": doc.get("window"), "shift": doc.get("shift")}


def load_run(st, now, *, max_loads, dry=False, start=None, end=None, force=False, load_1m=None,
             split_lookup=None) -> int:
    P = _P()
    try:
        isos = sessions(st, now, start=start, end=end)
    except P.SIT.ReadFault:
        print(json.dumps({"error": "index_read"}))
        return 1
    res = P.fill_night(st, now, load_1m=load_1m, split_lookup=split_lookup, max_loads=max_loads, write=not dry,
                       sessions=isos, force=force)
    faults = list(res.get("faults") or [])
    if "index_read" in faults:
        print(json.dumps({"error": "index_read"}))
        return 1
    built = res.get("_built") or {}
    for iso in isos:
        b = built.get(iso) or {}
        line = {"session": iso, "asked": len(b), "retry": sum(1 for f in b.values() if f.get("retry")),
                "terminal": sum(1 for f in b.values() if not f.get("retry")),
                "no_trade": sum(1 for f in b.values() if f.get("state") == P.FACT_STATES[2]),
                "faults": [f for f in faults if iso in f], "dry": bool(dry)}
        print(json.dumps(line, default=str))
    cards = 0
    if not dry:
        try:
            cards = P.write_cards(st, res.get("_charts") or {}, now)
        except P.SIT.WriteFault:
            faults.append("write:" + P.CARDS_ID)
        except P.SIT.ReadFault:
            faults.append("cards:ReadFault")
    print(json.dumps({"total": {"sessions": len(isos), "facts": res.get("facts"), "pending": res.get("pending"),
                                "no_trade": res.get("no_trade"), "loads": res.get("loads"),
                                "split_calls": res.get("split_calls"), "deferred_cap": res.get("deferred_cap"),
                                "cards": cards, "faults": faults, "dry": bool(dry)}}, default=str))
    try:
        doc = P.write_stats(st, now, write=not dry, built=built if dry else None)
        print(json.dumps(_score(doc), default=str))
    except P.SIT.WriteFault:
        faults.append("write:" + P.STATS_ID)
        print(json.dumps({"stats_error": "write:" + P.STATS_ID}))
    except Exception as exc:                                    # noqa: BLE001
        faults.append("stats:" + type(exc).__name__)
        print(json.dumps({"stats_error": type(exc).__name__}))
    return exit_code(faults)


def exit_code(faults) -> int:
    """0 only with no fault at all; any `write:` fault → 4; any other fault (a read, a session, the cards, the
    stats) → 5. The run is not reported as done unless every session and the scoreboard landed."""
    if _write_faults(faults):
        return 4
    return 5 if list(faults or []) else 0


def stats_only(st, now, *, window, shift, write) -> int:
    P = _P()
    try:
        doc = P.write_stats(st, now, write=bool(write), window=window, shift=shift)
    except P.SIT.ReadFault:
        print(json.dumps({"error": "index_read"}))
        return 1
    except P.SIT.WriteFault:
        print(json.dumps({"error": "write:" + P.STATS_ID}))
        return 4
    out = _score(doc)
    out["stored"] = bool(write) and window == P.PRIMARY_WINDOW and shift == P.SHUFFLE_SHIFT
    print(json.dumps(out, default=str))
    return 0


def rounding(st, *, start=None, end=None, load=None) -> int:
    P = _P()
    try:
        out = P.rounding_check(st, lo=start, hi=end, load=load)
    except P.SIT.ReadFault:
        print(json.dumps({"error": "index_read"}))
        return 1
    print(json.dumps(out, default=str))
    return 0


def main(argv=None, *, store=None, now=None, load_1m=None, split_lookup=None, cache_load=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.gajjala_si_poc_backfill", description=__doc__.split("\n")[0])
    ap.add_argument("--plan", action="store_true", help="print the facts wanted and the call bound — nothing written")
    ap.add_argument("--max-loads", dest="max_loads", type=int, help="the load run's whole budget (required)")
    ap.add_argument("--dry", action="store_true", help="compute and print only — nothing written")
    ap.add_argument("--force", action="store_true", help="re-read terminal facts too")
    ap.add_argument("--from", dest="start", help="YYYY-MM-DD — the first session")
    ap.add_argument("--to", dest="end", help="YYYY-MM-DD — the last session")
    ap.add_argument("--stats-only", dest="stats_only", action="store_true", help="re-read the stored facts")
    ap.add_argument("--window", choices=("rth", "ext"), default=None, help="a variant profile window (never stored)")
    ap.add_argument("--donor-shift", dest="donor_shift", type=int, default=None,
                    help="a variant donor shift (never stored)")
    ap.add_argument("--write", action="store_true", help="--stats-only: store the default scoreboard")
    ap.add_argument("--rounding-check", dest="rounding_check", action="store_true",
                    help="the cached days only: the engine's raw print vs the cents feed")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    now = now or datetime.now(timezone.utc)
    if not (args.rounding_check or args.stats_only or args.plan):
        if args.max_loads is None or args.max_loads <= 0:
            print(json.dumps({"error": "max_loads_required"}))
            return 2
        if in_rth(now):
            print(json.dumps({"error": "regular_hours"}))
            return 3
    P = _P()
    from chart_maps.gajjala import store as ST
    st = store if store is not None else ST.default()
    if st is None or st.coll(ST.STATE) is None:
        print(json.dumps({"error": "no_store"}))
        return 1
    if args.rounding_check:
        return rounding(st, start=args.start, end=args.end, load=cache_load)
    if args.stats_only:
        window = args.window or P.PRIMARY_WINDOW
        shift = P.SHUFFLE_SHIFT if args.donor_shift is None else args.donor_shift
        return stats_only(st, now, window=window, shift=shift, write=args.write)
    if args.plan:
        try:
            isos = sessions(st, now, start=args.start, end=args.end)
            cap = args.max_loads if args.max_loads else P.SIT.MAX_LOADS
            print(json.dumps(plan(st, now, isos=isos, cap=cap), default=str))
        except P.SIT.ReadFault:
            print(json.dumps({"error": "index_read"}))
            return 1
        return 0
    return load_run(st, now, max_loads=args.max_loads, dry=args.dry, start=args.start, end=args.end,
                    force=args.force, load_1m=load_1m, split_lookup=split_lookup)


if __name__ == "__main__":
    sys.exit(main())
