"""Placebo for the 📝 surge notes' words on the 🏎️ Dual Momentum charts. READ-ONLY.

Spec WP `docs-probe` [C4]. The table in `docs/chart_maps/dm_surge_notes_2026_12_20.md`
("measured with the shipped module") comes from this script. Same harness and
container as `dm_surge_notes_probe.py` (the `fallen_tab_probe.py` recipe, by
import: writes are recorded no-ops, sockets other than Mongo are refused,
providers stubbed), outside 09:30-16:05 ET on weekdays:

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -e DM_SURGE_PROBE_OUT=/out \\
      -v <worktree>/backend:/app:ro -v <outdir>:/out -w /out \\
      cheetah-api:latest python -u /app/scripts/dm_surge_notes_placebo.py

It reads `pool.json` (written by the probe: the 80 pool symbols) and imports
`chart_maps.dm_surges` for EVERY rule — `find_surges`, `surge_items`,
`start_word`, `wordable`, `group_span`, `closes_map` — no second implementation. Sources are
`fallen_catalysts.company_profiles` + `fallen_catalysts.load`, the earnings
history from `earnings_watch.reports_map` when it exists, else
`last_report_map` (the build's step 4).

For the last 3 × SURGE_MONTH sessions and for the whole lookback:
  P1  share of surge FIRST sessions whose start items give a word (and carry
      each kind: earnings, analyst change, analyst maintained, medical, 8-K,
      news) vs the share of ORDINARY sessions the same function would give one;
      an ordinary session = neither it nor the session before sits inside any
      surge on file (`find_surges` over every closed bar). The ordinary session
      is handed to `surge_items` as a one-session run (base = the session
      before, first = high = that session), so the start window is the same
      `TAG_BEFORE` session before to that session's close.
  P2  share of later-inside sessions (after the first session, up to the high)
      on which a mark sits (a wordable `during` item's reaction session) vs the
      share of ordinary sessions on which a wordable item first reacts.
  P3  theme roster median above zero (`group_span(...)["theme_median_pct"]`):
      surge spans (base close -> high close) vs same-name same-length windows
      touching no surge. Names on a roster only.
  P4  the critic's whole-span table (§1.4 C): any item of each kind dated inside
      the span, surge spans vs the same placebo windows.
Every difference carries a name-clustered bootstrap 95% interval (names
resampled with replacement, BOOT_N draws, seeded) and the number of names.

NO TRADE IS DEFINED, so no expectancy and no stop-out rate exist: these are
base rates of "something on file", nothing more. UNMEASURED as a signal.
Re-run after the earnings history has filled (about three weeknights of the
17:45 sweep after a `cron` deploy): until then every earnings number is a floor.

Exit codes: 0 done · 1 a NaN in the output, a data write or a refused connect ·
2 refused inside 09:30-16:05 ET on a weekday · 3 `chart_maps.dm_surges` not
importable or `pool.json` missing (the doc tables stay PENDING).
`--self-test` checks the bootstrap and the rate helpers only.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import fallen_tab_probe as FTP                                    # noqa: E402  (the harness, by import)
import dm_surge_notes_probe as PROBE                              # noqa: E402  (RTH guard, JSON check)

ET = ZoneInfo("America/New_York")
OUT = Path(os.environ.get("DM_SURGE_PROBE_OUT", "/out"))
SEED = 20261220
BOOT_N = 4000
P1_KEYS = ("word", "earnings", "analyst_change", "analyst_maintained", "medical", "filing", "news")
NO_TRADE = ("No trade is defined, so no expectancy and no stop-out rate exist: these are "
            "base rates of what was on file, nothing more.")

EXIT_OK, EXIT_FAIL, EXIT_RTH, EXIT_PENDING = 0, 1, 2, 3


# ---------------------------------------------------------------------------
# pure helpers (exercised by --self-test)
# ---------------------------------------------------------------------------
def new_cell() -> list:
    """[surge_n, surge_hit, ordinary_n, ordinary_hit] for one name and one key."""
    return [0, 0, 0, 0]


def rate_row(per_name: dict, rng: random.Random, boot_n: int = BOOT_N) -> dict:
    """Pooled shares, the difference in points and its name-clustered bootstrap
    95% interval. `per_name` = {name: [surge_n, surge_hit, ordinary_n, ordinary_hit]}."""
    tot = [sum(v[i] for v in per_name.values()) for i in range(4)]
    sp = 100.0 * tot[1] / tot[0] if tot[0] else None
    op = 100.0 * tot[3] / tot[2] if tot[2] else None
    diff = None if sp is None or op is None else sp - op
    names = sorted(n for n, v in per_name.items() if v[0] and v[2])
    lo = hi = None
    if len(names) >= 2 and diff is not None:
        draws = []
        for _ in range(int(boot_n)):
            pick = [names[rng.randrange(len(names))] for _ in names]
            s0 = sum(per_name[q][0] for q in pick)
            s1 = sum(per_name[q][1] for q in pick)
            p0 = sum(per_name[q][2] for q in pick)
            p1 = sum(per_name[q][3] for q in pick)
            if s0 and p0:
                draws.append(100.0 * (s1 / s0 - p1 / p0))
        if draws:
            draws.sort()
            lo = draws[int(0.025 * (len(draws) - 1))]
            hi = draws[int(0.975 * (len(draws) - 1))]
    r = lambda x, k=2: None if x is None else round(x, k)
    return {"surge_n": tot[0], "surge_hit": tot[1], "surge_pct": r(sp),
            "ordinary_n": tot[2], "ordinary_hit": tot[3], "ordinary_pct": r(op),
            "diff_pts": r(diff, 1), "ci95": [r(lo, 1), r(hi, 1)], "names": len(names)}


def start_keys(items, DS, change_actions) -> set:
    """The P1 keys one session's START items carry (`DS.start_word` decides "word")."""
    got = set()
    starts = [it for it in items or [] if it.get("role") == "start"]
    for it in starts:
        k = it.get("kind")
        if k == "analyst":
            got.add("analyst_change" if it.get("action") in change_actions else "analyst_maintained")
        elif k:
            got.add(k)
    if DS.start_word(items or []) is not None:
        got.add("word")
    return got


def self_test() -> int:
    bad = []
    rng = random.Random(SEED)
    same = {f"N{i}": [10, 2, 100, 20] for i in range(20)}
    row = rate_row(same, rng, 500)
    if not (row["diff_pts"] == 0.0 and row["ci95"][0] <= 0 <= row["ci95"][1]):
        bad.append(f"equal rates: {row}")
    rng = random.Random(SEED)
    apart = {f"N{i}": [10, 6, 100, 5] for i in range(20)}
    row = rate_row(apart, rng, 500)
    if not (row["diff_pts"] == 55.0 and row["ci95"][0] > 0):
        bad.append(f"clear difference: {row}")
    a = rate_row(apart, random.Random(SEED), 300)
    b = rate_row(apart, random.Random(SEED), 300)
    if a != b:
        bad.append("NEG not reproducible under the same seed")
    row = rate_row({}, random.Random(SEED), 100)
    if not (row["diff_pts"] is None and row["ci95"] == [None, None] and row["names"] == 0):
        bad.append(f"NEG empty: {row}")
    row = rate_row({"A": [5, 1, 50, 5]}, random.Random(SEED), 100)
    if row["ci95"] != [None, None] or row["names"] != 1:
        bad.append(f"NEG one name must give no interval: {row}")
    row = rate_row({"A": [0, 0, 50, 5], "B": [0, 0, 40, 1]}, random.Random(SEED), 100)
    if row["surge_pct"] is not None or row["diff_pts"] is not None:
        bad.append(f"NEG no surge sessions: {row}")

    class _DS:
        @staticmethod
        def start_word(items):
            return next((i["kind"] for i in items if i.get("role") == "start"
                         and i.get("kind") in ("earnings", "medical")), None)
    keys = start_keys([{"role": "start", "kind": "analyst", "action": "main"},
                       {"role": "start", "kind": "news"},
                       {"role": "during", "kind": "earnings"}], _DS, ("up", "down", "init"))
    if keys != {"analyst_maintained", "news"}:
        bad.append(f"NEG maintained / headline / during must give no word: {keys}")
    keys = start_keys([{"role": "start", "kind": "analyst", "action": "up"},
                       {"role": "start", "kind": "medical"}], _DS, ("up", "down", "init"))
    if keys != {"analyst_change", "medical", "word"}:
        bad.append(f"start word keys: {keys}")
    sh = _shift({"base_i": 10, "first_i": 11, "high_i": 15, "date": "x"}, 10)
    if sh != {"base_i": 0, "first_i": 1, "high_i": 5, "date": "x"}:
        bad.append(f"shift: {sh}")
    print(json.dumps({"self_test": "fail" if bad else "pass", "failed": bad}, indent=2))
    return EXIT_FAIL if bad else EXIT_OK


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------
def _earnings_reader(syms, names, db):
    """The build's step 4: the stored report history when the module has it."""
    from sepa import earnings_watch as EW
    fn = getattr(EW, "reports_map", None) or EW.last_report_map
    return fn(syms) or {}


def _pseudo_run(days, closes, lo_i, first_i, hi_i) -> dict:
    """A window in `find_surges`' row shape, so `surge_items` reads it like a surge."""
    return {"base_i": lo_i, "first_i": first_i, "high_i": hi_i,
            "base_date": days[lo_i], "date": days[first_i], "high_date": days[hi_i],
            "base_close": closes[lo_i], "high_close": closes[hi_i],
            "pct": (closes[hi_i] / closes[lo_i] - 1.0) * 100.0 if closes[lo_i] else None,
            "sessions": hi_i - lo_i, "fast": False, "open": hi_i == len(days) - 1}


def _shift(run: dict, off: int) -> dict:
    """A copy of `run` with its bar indices relative to a slice starting at `off`."""
    out = dict(run)
    for k in ("base_i", "first_i", "high_i"):
        if isinstance(out.get(k), int):
            out[k] = out[k] - off
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Placebo for the DM surge notes (read-only).")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--pool", default=None, help="pool.json (default: $DM_SURGE_PROBE_OUT/pool.json)")
    ap.add_argument("--now", default=None, help="ISO datetime in ET (default: now)")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()

    wall = datetime.now(ET)
    if PROBE.in_rth(wall):
        print(f"refused: {wall.isoformat(timespec='minutes')} is inside 09:30-16:05 ET on a weekday")
        return EXIT_RTH
    pool_path = Path(args.pool) if args.pool else OUT / "pool.json"
    if not pool_path.exists():
        print(f"PENDING: {pool_path} missing — run dm_surge_notes_probe.py first")
        return EXIT_PENDING

    FTP.block_network()
    FTP.block_writes()
    FTP.stub_providers()
    try:
        from chart_maps import dm_surges as DS
    except Exception as exc:                                    # noqa: BLE001
        print(f"PENDING: chart_maps.dm_surges not importable ({exc})")
        return EXIT_PENDING
    from chart_maps import fallen_catalysts as FC
    from rotation import tracker as T
    from sepa import prices
    from sepa import universe as U
    from supply_demand.demand_reentry import split_today_partial

    t_start = time.perf_counter()
    now = (datetime.fromisoformat(args.now).replace(tzinfo=ET) if args.now else wall)
    pool = json.loads(pool_path.read_text(encoding="utf-8"))
    syms = [str(s).upper() for s in pool.get("syms") or []]
    change_actions = tuple(FC.ANALYST_CHANGE_ACTIONS)

    closed_frames: dict = {}

    def closed_series(frames):
        out = {}
        for s, df in (frames or {}).items():
            c = split_today_partial(df, now)[0] if df is not None else None
            if c is None or len(c) < 2:
                continue
            closed_frames[s] = c
            out[s] = ([x.strftime("%Y-%m-%d") for x in c.index],
                      [float(x) for x in c["close"].tolist()])
        return out

    series = closed_series(prices.bulk_cached_frames(syms))
    prof = FC.company_profiles(syms)
    src = FC.load(syms, names={s: (prof.get(s) or {}).get("name") for s in syms},
                  readers={"earnings": _earnings_reader})
    group = {T.BENCHMARK} | set(T.SECTOR_ETF.values())
    for s in syms:
        th = U.THEME_BY_TICKER.get(s)
        if th:
            group |= {str(m).upper() for m in (U.THEME_UNIVERSE.get(th) or [])}
    gser = closed_series(prices.bulk_cached_frames(sorted(group - set(series))))
    gser.update({g: series[g] for g in group if g in series})
    tail = DS.LOOKBACK + DS.SURGE_MONTH + 1
    closes_by_sym = {g: DS.closes_map(f, tail=tail) for g, f in closed_frames.items()}
    load_s = round(time.perf_counter() - t_start, 2)

    eras = ((f"last_{3 * DS.SURGE_MONTH}_sessions", 3 * DS.SURGE_MONTH),
            ("whole_lookback", DS.LOOKBACK))
    out = {"script": "backend/scripts/dm_surge_notes_placebo.py", "seed": SEED, "boot_n": BOOT_N,
           "now": now.isoformat(), "wall": wall.isoformat(timespec="seconds"),
           "pool_n": len(syms), "names_with_bars": len(series),
           "as_of": max((d[-1] for d, _c in series.values()), default=None),
           "constants": {k: getattr(DS, k, None) for k in (
               "SURGE_MIN_PCT", "SURGE_WEEK", "SURGE_MONTH", "LOOKBACK", "TAG_BEFORE",
               "EVENT_MARKS", "THEME_TAG_CUT")},
           "word_kinds": list(getattr(DS, "WORD_KINDS", ()) or ()),
           "analyst_word_actions": getattr(DS, "ANALYST_WORD_ACTIONS", None),
           "earnings_reader": ("reports_map" if _has_reports_map() else "last_report_map"),
           "sources": {k: {"available": v.get("available"), "names": v.get("names"),
                           "first": v.get("first"), "last": v.get("last")}
                       for k, v in src.items() if k in DS.TAG_KINDS},
           "no_trade": NO_TRADE, "eras": {}}

    for era_name, era_len in eras:
        t_era = time.perf_counter()
        p1 = {k: {} for k in P1_KEYS}
        p2: dict = {}
        p3: dict = {}
        p4 = {k: {} for k in ("any",) + tuple(DS.TAG_KINDS)}
        for s, (d, c) in series.items():
            n = len(d)
            e0 = max(1, n - era_len)
            ix = {x: i for i, x in enumerate(d)}
            runs = []
            for r in DS.find_surges(d, c):
                L, F, P = ix.get(r.get("base_date")), ix.get(r.get("date")), ix.get(r.get("high_date"))
                if None not in (L, F, P):
                    runs.append((r, L, F, P))
            busy = set()
            for r in DS.find_surges(d, c, lookback=n):
                L, P = ix.get(r.get("base_date")), ix.get(r.get("high_date"))
                if L is not None and P is not None:
                    busy.update(range(L, P + 1))
            for k in P1_KEYS:
                p1[k][s] = new_cell()
            p2[s] = new_cell()
            sector = (prof.get(s) or {}).get("sector")
            roster = bool(U.THEME_BY_TICKER.get(s))
            if roster:
                p3[s] = new_cell()
            for k in p4:
                p4[k][s] = new_cell()

            def items_of(run, F, P):
                # Only the sessions from TAG_BEFORE before the first session to the
                # high can hold the tag window's low or a reaction day of an item
                # dated inside it and public by the high's close, so the slice is
                # exact; the run's indices are shifted to the slice.
                lo = max(0, F - DS.TAG_BEFORE)
                return DS.surge_items(s, _shift(run, lo), d[lo:P + 1], src)

            # P1 / P2 — surge first sessions and later-inside sessions
            for r, L, F, P in runs:
                items = items_of(r, F, P)
                if F >= e0:
                    got = start_keys(items, DS, change_actions)
                    for k in P1_KEYS:
                        p1[k][s][0] += 1
                        p1[k][s][1] += k in got
                marks = set()
                if getattr(DS, "EVENT_MARKS", True):
                    marks = {it.get("reaction") for it in items
                             if it.get("role") == "during" and DS.wordable(it)}
                for q in range(F + 1, P + 1):
                    if q >= e0:
                        p2[s][0] += 1
                        p2[s][1] += d[q] in marks
                # P3 / P4 — the whole span
                if F >= e0:
                    if roster:
                        g = DS.group_span(s, d[L], d[P], sector, closes_by_sym) or {}
                        if g.get("theme_median_pct") is not None:
                            p3[s][0] += 1
                            p3[s][1] += g["theme_median_pct"] > 0
                    kinds = {it.get("kind") for it in items}
                    for k in p4:
                        p4[k][s][0] += 1
                        p4[k][s][1] += (bool(kinds) if k == "any" else k in kinds)
                    ln = P - L
                    for st in range(0, n - ln):
                        if st + 1 < e0 or any(q in busy for q in range(st, st + ln + 1)):
                            continue
                        pr = _pseudo_run(d, c, st, st + 1, st + ln)
                        pk = {it.get("kind") for it in items_of(pr, st + 1, st + ln)}
                        for k in p4:
                            p4[k][s][2] += 1
                            p4[k][s][3] += (bool(pk) if k == "any" else k in pk)
                        if roster:
                            g = DS.group_span(s, d[st], d[st + ln], sector, closes_by_sym) or {}
                            if g.get("theme_median_pct") is not None:
                                p3[s][2] += 1
                                p3[s][3] += g["theme_median_pct"] > 0
            # P1 / P2 — ordinary sessions
            for k_i in range(e0, n):
                if k_i in busy or (k_i - 1) in busy:
                    continue
                pr = _pseudo_run(d, c, k_i - 1, k_i, k_i)
                items = items_of(pr, k_i, k_i)
                got = start_keys(items, DS, change_actions)
                for k in P1_KEYS:
                    p1[k][s][2] += 1
                    p1[k][s][3] += k in got
                p2[s][2] += 1
                p2[s][3] += any(it.get("role") == "start" and it.get("reaction") == d[k_i]
                                and DS.wordable(it) for it in items)
        rng = random.Random(f"{SEED}-{era_name}")
        out["eras"][era_name] = {
            "sessions": era_len,
            "P1_start_word_vs_ordinary_sessions": {k: rate_row(v, rng) for k, v in p1.items()},
            "P2_later_marks_vs_ordinary_sessions": rate_row(p2, rng),
            "P3_theme_median_above_zero_vs_same_length_windows": rate_row(p3, rng),
            "P4_whole_span_any_item_vs_same_length_windows": {k: rate_row(v, rng)
                                                              for k, v in p4.items()},
            "seconds": round(time.perf_counter() - t_era, 1),
        }
        print(f"[{era_name}] done in {out['eras'][era_name]['seconds']} s", flush=True)

    out["load_s"] = load_s
    out["attempted_writes"] = sorted(set(FTP.ATTEMPTED))
    out["attempted_data_writes"] = sorted(set(PROBE.data_writes(FTP.ATTEMPTED)))
    out["refused_connects"] = list(FTP.REFUSED)
    raw, nan_free = PROBE.dumps_api(out)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dm_surge_placebo.json").write_bytes(raw)
    for era_name, e in out["eras"].items():
        print(f"== {era_name}")
        for k, row in e["P1_start_word_vs_ordinary_sessions"].items():
            print(f"  P1 {k:<19} surge {row['surge_pct']}% ({row['surge_hit']}/{row['surge_n']})"
                  f"  ordinary {row['ordinary_pct']}% ({row['ordinary_hit']}/{row['ordinary_n']})"
                  f"  diff {row['diff_pts']} pts 95% {row['ci95']} names {row['names']}")
        for label, key in (("P2 later marks", "P2_later_marks_vs_ordinary_sessions"),
                           ("P3 theme > 0", "P3_theme_median_above_zero_vs_same_length_windows")):
            row = e[key]
            print(f"  {label:<22} surge {row['surge_pct']}%  ordinary {row['ordinary_pct']}%"
                  f"  diff {row['diff_pts']} pts 95% {row['ci95']} names {row['names']}")
        row = e["P4_whole_span_any_item_vs_same_length_windows"]["any"]
        print(f"  P4 any item            surge {row['surge_pct']}%  placebo {row['ordinary_pct']}%"
              f"  diff {row['diff_pts']} pts 95% {row['ci95']} names {row['names']}")
    print(NO_TRADE)
    bad = (not nan_free) or bool(out["attempted_data_writes"]) or bool(out["refused_connects"])
    if bad:
        print(f"FAIL: nan_free={nan_free} data_writes={out['attempted_data_writes']} "
              f"refused={out['refused_connects']}")
    return EXIT_FAIL if bad else EXIT_OK


def _has_reports_map() -> bool:
    try:
        from sepa import earnings_watch as EW
        return callable(getattr(EW, "reports_map", None))
    except Exception:                                           # noqa: BLE001
        return False


if __name__ == "__main__":                                   # pragma: no cover
    raise SystemExit(main())
