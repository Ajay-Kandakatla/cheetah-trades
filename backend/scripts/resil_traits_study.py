"""Resilience traits study (2026-12-07) - the CLI (design 3.12).

    python resil_traits_study.py smoke   --out /out
    python resil_traits_study.py fetch   --out /out
    python resil_traits_study.py analyse --out /out --prereg-commit <hash> [--limit N]
    python resil_traits_study.py fund    --out /out --prereg-commit <hash>

Read-only: every pymongo write is a recorded no-op (`RS.block_writes`); the
Massive key is a request param only and never printed. Every stage refuses
09:00-16:30 ET unless --force-window. Runs in a THROWAWAY container only.
`--limit N` is a plumbing smoke on a STRIDE sample of N rows (never the first
N) plus the owner's names: it prints counts only - no contrast, interval or
verdict - and writes none of the result files.

Fetch, re-run 2026-12-07 21:15 ET after the audit fixes (out/fetch_meta.json;
as-of 2026-12-07, 1,511 sessions 2020-12-01..2026-12-07, 8,953 rows, 0 days
missing, offline from the file cache):
  cache gate   3,524 of 3,528 names agree on every closed day (0.9989; was
               3,332 of 3,530 = 0.9439, failed). Still disagreeing, dropped as
               data_inconsistent: CASK, MCHB, STRR, SUPN (rename links whose
               ticker history in the cache is another company's).
  split gate   2,489 checked, 8 flagged, 134 too small to tell - passes.
  stitch       552 links (was 386), 163 rebased on the new ticker's later
               splits (162 of them shrink the switch-day step), 33 given their
               own row because the old string was reused (FB->META, IIVI->COHR);
               not linked: gap 22, overlap 8 (was 43), scale 17 (was 148),
               no_figi 1,948, no_row 8.
Smoke 2026-12-07 (out/smoke.json): the dated list of 2022-01-03 has 11,587
tickers; share_class_figi on 5,369 of 6,169 CS + ADRC rows.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

from scripts import resil_traits_data as D
from scripts import resil_traits_rows as R
from scripts import resil_traits_stats as S
from scripts import resiliency_study as RS

SMOKE_DAY = "2022-01-03"                 # the critic's probe date (design 1.8): a dated list of a past session
SMOKE_GONE = ("TWTR", "SIVB", "ATVI", "BBBY")   # no longer trade; typed CS on that date (design 1.8)
RESULT_FILES = ("tables.json", "report_tables.md", "today_names.json", "resil_traits_measured.json")


def log(*a):
    print(*a, flush=True)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Resilience traits study (read-only).")
    ap.add_argument("stage", choices=("smoke", "fetch", "analyse", "fund"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force-window", action="store_true")
    ap.add_argument("--prereg-commit", default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--sim-seeds", type=int, default=S.SIM_SEEDS)
    return ap.parse_args(argv)


def _refuse(msg) -> int:
    print(f"REFUSED: {msg}", file=sys.stderr, flush=True)
    return 2


# ---------------------------------------------------------------------------
# stage 0: smoke
# ---------------------------------------------------------------------------
def stage_smoke(a, out: Path, *, http=None, key=None, frames_fn=None, cal_fn=None) -> int:
    t0 = time.time()
    rep = {"stage": "smoke", "study": D.STUDY}
    rep["constants"] = {"BENCH": D.BENCH, "QQQ": D.QQQ, "BETA_N": D.BETA_N, "SIGMA_N": D.SIGMA_N,
                        "H_FWD": list(D.H_FWD), "RET": [D.RET_3M, D.RET_6M, D.RET_12M],
                        "MIN_PRICE": D.MIN_PRICE, "MIN_DVOL": D.MIN_DVOL, "TYPES_OK": sorted(D.TYPES_OK),
                        "JUMP_SENS": D.JUMP_SENS, "DRAWS": D.DRAWS, "BLOCK": D.BLOCK,
                        "MIN_SESSIONS": D.MIN_SESSIONS, "SPLITS_URL": D.SPLITS_URL}
    log("imports ok;", json.dumps(rep["constants"]))
    k = D._key(key)
    rep["key_present"] = bool(k)
    if not k:
        return _refuse("no Massive stocks key in the environment")
    days, closes = (cal_fn or D.session_days)(k, D.FETCH_FROM, None)
    rep["calendar"] = {"sessions": len(days), "first": days[0] if days else None,
                       "last": days[-1] if days else None}
    log(f"calendar: {len(days)} sessions {rep['calendar']['first']} .. {rep['calendar']['last']}")
    types, figi, complete, calls = D.fetch_type_map_asof(SMOKE_DAY, http=http, key=k)
    csadr = [t for t, ty in types.items() if ty in D.TYPES_OK]
    with_figi = sum(1 for t in csadr if figi.get(t))
    gone = {t: types.get(t) for t in SMOKE_GONE}
    rep["types_dated"] = {"date": SMOKE_DAY, "tickers": len(types), "complete": complete, "calls": calls,
                          "cs_adrc": len(csadr), "cs_adrc_with_figi": with_figi, "gone_typed": gone,
                          "FB": types.get("FB"), "META": types.get("META")}
    log(f"dated type list {SMOKE_DAY}: {len(types)} tickers in {calls} calls, complete {complete}; "
        f"CS+ADRC {len(csadr)}, with share_class_figi {with_figi}; gone-and-typed {gone}; "
        f"FB {types.get('FB')} META {types.get('META')}")
    g = D.fetch_grouped(SMOKE_DAY, http=http, key=k) or {}
    rep["grouped"] = {"day": SMOKE_DAY, "bars": len(g), "GOOGL": g.get("GOOGL"), "AMZN": g.get("AMZN"),
                      "gone_present": {t: (t in g) for t in SMOKE_GONE}}
    log(f"grouped {SMOKE_DAY}: {len(g)} bars; GOOGL {g.get('GOOGL')}; AMZN {g.get('AMZN')}; "
        f"gone present {rep['grouped']['gone_present']}")
    rows, sc, scalls = D.fetch_splits_range(SMOKE_DAY, "2022-01-31", http=http, key=k)
    rep["splits"] = {"rows": len(rows), "complete": sc, "calls": scalls, "first": rows[:2]}
    log(f"splits {SMOKE_DAY}..2022-01-31: {len(rows)} rows in {scalls} calls, complete {sc}")
    fr = (frames_fn or _bulk_frames)([D.BENCH, "BE"])
    rep["mongo"] = {s: {"bars": int(len(f)), "last": str(f.index[-1])[:10]} for s, f in (fr or {}).items()
                    if f is not None and len(f)}
    log(f"mongo read: {rep['mongo']}")
    rep["attempted_writes"] = sorted(set(RS.ATTEMPTED))
    rep["runtime_sec"] = round(time.time() - t0, 1)
    (out / "smoke.json").write_text(S.dumps(rep) + "\n", encoding="utf-8")
    log(f"attempted writes {rep['attempted_writes']}; {rep['runtime_sec']}s -> {out / 'smoke.json'}")
    ok = bool(days) and complete and bool(g) and sc and any(v in D.TYPES_OK for v in gone.values())
    if not any(v in D.TYPES_OK for v in gone.values()):
        log("COHORT: the dated list typed none of the gone names -> survivors_only")
    return 0 if ok else 1


def _bulk_frames(syms):
    from sepa import prices
    return prices.bulk_cached_frames(syms)


# ---------------------------------------------------------------------------
# stage 1: fetch
# ---------------------------------------------------------------------------
def legs_all(days, closes) -> dict:
    return {tier: D.selloff_legs(days, closes, x, tier) for tier, x in D.TIERS.items()}


def lowest_tier() -> str:
    return min(D.TIERS, key=D.TIERS.get)


def stage_fetch(a, out: Path, now_et, *, cache=None, cal_fn=None, frames_fn=None, universe_fn=None) -> int:
    t0 = time.time()
    k = D._key()
    if not k and not a.offline:
        return _refuse("no Massive stocks key in the environment")
    cache = cache or D.Cache(out, offline=a.offline)
    days, closes = (cal_fn or D.session_days)(k, D.FETCH_FROM, None)
    as_of = a.as_of or D.as_of(days, now_et)
    keep_i = [i for i, d in enumerate(days) if d <= as_of]
    days, closes = [days[i] for i in keep_i], [closes[i] for i in keep_i]
    legs = legs_all(days, closes)
    for tier, gs in legs.items():
        for g in gs:
            log(f"leg {tier}: {g['peak']} -> {g['trough']} {g['spy_dd_pct']}% {g['sessions']}s "
                f"open {g['open']} confirmed {g['confirmed_on']} {g.get('dropped', '')}")
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda d: cache.grouped(d) is not None, days))
    map_dates = sorted({g["peak"] for gs in legs.values() for g in D.usable(gs)})
    maps, maps_complete = [], True
    for d in map_dates + [None]:
        t, f, comp, _ = cache.types(d)
        maps_complete &= bool(comp)
        maps.append({"date": d or as_of, "types": t, "figi": f})
    screen = (universe_fn or D.screen_universe)()
    screen_m = sorted({D.massive_spelling(s) for s in screen})
    keep = {t for m in maps for t, ty in m["types"].items() if ty in D.TYPES_OK} | set(screen_m) | {D.BENCH, D.QQQ}
    spl, spl_ok = [], True
    for y in range(int(D.FETCH_FROM[:4]), int(as_of[:4]) + 1):
        rows, comp, _ = cache.splits(y, as_of)
        spl += rows
        spl_ok &= bool(comp)
    st = D.build_store(cache, days, keep)
    st, stitch = D.stitch_renames(st, maps, spl)
    st.splits = spl
    frames = (frames_fn or _bulk_frames)(list(screen) + [D.BENCH, D.QQQ])
    cval = D.validate_against_cache(st, frames, as_of)
    sval = D.validate_splits(st, spl, complete=spl_ok)
    D.save_store(st, out / "bars.npz")
    meta = {"as_of": as_of, "first_day": days[0], "last_day": days[-1], "sessions": len(days),
            "requests": dict(cache.stats, calendar=1), "missing_days": st.missing_days,
            "maps": [{"date": m["date"], "tickers": len(m["types"])} for m in maps],
            "maps_complete": maps_complete, "complete": (not st.missing_days) and maps_complete,
            "cache_validation": cval, "split_validation": sval, "stitch": stitch,
            "cohort": "point_in_time_listed", "screen_universe": screen, "spy_closes": closes,
            "attempted_writes": sorted(set(RS.ATTEMPTED)), "runtime_sec": round(time.time() - t0, 1)}
    (out / "fetch_meta.json").write_text(S.dumps(meta) + "\n", encoding="utf-8")
    log(f"fetch: {len(days)} sessions {days[0]}..{days[-1]}; rows {len(st.tickers)}; missing days "
        f"{len(st.missing_days)}; maps complete {maps_complete}; requests {meta['requests']}")
    log(f"cache gate: {cval['names_agree_every_day']}/{cval['names_checked']} share {cval['share']} "
        f"ok {cval['gate_ok']}; split gate: checked {sval['checked']} flagged {sval['flagged']} "
        f"too small {sval['too_small_to_tell']} ok {sval['gate_ok']}; stitch links {stitch['n_links']} "
        f"not linked {stitch['not_linked']}")
    return 0 if meta["complete"] and cval["gate_ok"] and sval["gate_ok"] else 1


# ---------------------------------------------------------------------------
# stage 2: analyse
# ---------------------------------------------------------------------------
def _windows(store, days, closes):
    legs = legs_all(days, closes)
    low = legs[lowest_tier()]
    tiles = {}
    typical = {}
    for tier, gs in legs.items():
        u = D.usable(gs)
        if not u:
            tiles[tier] = []
            continue
        typical[tier] = float(np.mean([g["sessions"] for g in u]))
        length = int(round(float(np.median([g["sessions"] for g in u]))))
        tiles[tier], _ = D.placebo_tiles(days, closes, low, length)
    return legs, tiles, typical, R.window_list(days, closes, legs, tiles)


def stage_analyse(a, out: Path, now_et, *, sector_fn=None, etf_fn=None, mcap_fn=None, scan_path=None) -> int:
    t0 = time.time()
    smoke = a.limit is not None
    if not smoke and not (a.prereg_commit or "").strip():
        return _refuse("a non-smoke analyse needs --prereg-commit (commit the prereg first)")
    mp = out / "fetch_meta.json"
    if not mp.exists():
        return _refuse("no fetch_meta.json - run fetch first")
    meta = json.loads(mp.read_text(encoding="utf-8"))
    try:
        D.check_complete(meta)
    except D.GateError as exc:
        return _refuse(str(exc))
    st = D.load_store(out / "bars.npz")
    days = st.days
    spy_row = D.row_of(st, D.BENCH, len(days) - 1)
    closes = [float(c) for c in st.c[spy_row]]
    legs, tiles, typical, windows = _windows(st, days, closes)
    screen = meta.get("screen_universe") or []
    screen_m = {D.massive_spelling(s) for s in screen}
    etf = (etf_fn or _etf_set)(screen)
    etf_m = {D.massive_spelling(s) for s in etf}
    sectors = (sector_fn or _sector_map)()
    incons = {"names": {d["sym"] for d in meta["cache_validation"].get("disagree") or []},
              "splits": [(f["ticker"], st.index.get(f["execution_date"], -10 ** 9))
                         for f in meta["split_validation"].get("flagged_list") or []]}
    rows = R.build(st, windows=windows, maps=st.maps, screen_massive=screen_m, etf_massive=etf_m,
                   sector_map=sectors, mcap_fn=mcap_fn, as_of=meta["as_of"], workers=a.workers,
                   limit=a.limit, legs_lowest=legs[lowest_tier()], stitch=meta.get("stitch"),
                   typical_sessions=typical, inconsistent=incons, log=log)
    t_rows = round(time.time() - t0, 1)
    counts = {w["id"]: {"members": int(len(rows["names"][w["id"]])),
                        "panel": int(rows["names"][w["id"]]["in_panel"].sum()) if len(rows["names"][w["id"]]) else 0,
                        "ended": int(rows["names"][w["id"]]["ended_in_window"].sum()) if len(rows["names"][w["id"]]) else 0,
                        "drops": rows["drops"][w["id"]]} for w in rows["windows"]}
    if smoke:
        (out / "rows_smoke.pkl").write_bytes(pickle.dumps(rows))
        for w in rows["windows"]:
            c = counts[w["id"]]
            log(f"{w['id']}: {w['start']}..{w['end']} L {w['sessions']} members {c['members']} panel "
                f"{c['panel']} ended {c['ended']} drops {c['drops']}")
        prim = [w for w in rows["windows"] if w["tier"] == D.PRIMARY_TIER and w["kind"] == "selloff"]
        for w in prim:
            df = rows["names"][w["id"]]
            if len(df):
                fl = {c: int(sum(1 for x in df[c] if x is not None and x == x and bool(x))) for c in S.FLAG_COLS}
                log(f"flags {w['start']}: {fl}")
        log(f"windows_by_year {json.dumps(rows['meta']['windows_by_year'])}")
        log(f"SMOKE (--limit {a.limit}, stride sample): counts only; rows {t_rows}s; "
            f"attempted writes {sorted(set(RS.ATTEMPTED))}")
        return 0
    (out / "rows.pkl").write_bytes(pickle.dumps(rows))
    art = run_stats(rows, meta, legs, a, now_et, out, st=st, sectors=sectors, screen_m=screen_m, etf_m=etf_m,
                    mcap_fn=mcap_fn, scan_path=scan_path, counts=counts)
    art["runtime_sec"] = round(time.time() - t0, 1)
    write_results(art, out)
    log(f"analyse: done in {art['runtime_sec']}s -> {out}")
    return 0


def run_stats(rows, meta, legs, a, now_et, out, *, st, sectors, screen_m, etf_m, mcap_fn, scan_path, counts):
    fam = rows["meta"]["family_keys"]
    tiers = {}
    for tier in D.TIERS:
        S_w, P_w = S.tier_windows(rows, tier)
        if not S_w:
            tiers[tier] = {"traits": {}, "n_legs": 0}
            continue
        res = S.analyse_tier(rows, tier, fam, len(fam), verdicts=(tier == D.PRIMARY_TIER))
        oos = [w for w in S_w if w.get("role") != "is"]
        tiers[tier] = {
            "traits": res,
            "ranking": sorted([k for k in res if res[k].get("raw_pp") is not None],
                              key=lambda k: -abs(res[k]["raw_pp"])),
            "legs": [{**{k: w.get(k) for k in ("start", "end", "sessions", "spy_dd_pct", "open", "confirmed_on",
                                                 "role", "year")}, "peak": w["start"], "trough": w["end"],
                      "n_names": counts[w["id"]]["panel"]} for w in S_w],
            "windows_by_year": rows["meta"]["windows_by_year"].get(tier),
            "n_legs": len(S_w), "n_oos_legs": len(oos), "n_oos_years": len({w["year"] for w in oos}),
            "n_tiles": len(P_w),
            "n_selloff_sessions": int(sum(w["sessions"] for w in S_w)),
            "n_placebo_sessions": int(sum(w["sessions"] for w in P_w)),
            "typical_sessions": rows["meta"]["typical_sessions"].get(tier),
            "joint": S.joint(rows, tier), "rank_corr": S.rank_corr(rows, tier),
            "scalars": S.scalars(rows, tier, list(D.PRICE_TRAITS)) if tier == D.PRIMARY_TIER else None}
    contam, flag_names = S.contamination(rows, D.PRIMARY_TIER)
    for leg, names in flag_names.items():
        (out / f"flags_{leg}.json").write_text(S.dumps(names) + "\n", encoding="utf-8")
    after = {lab: S.after_low(rows, labeling=lab, word=(lab == "held")) for lab in S.LABELINGS}
    sim = S.sim_null(range(1, a.sim_seeds + 1), family_size=len(fam))
    ended_after = sum(int(np.isnan(np.asarray(fp["Y_raw"], float)).any(axis=1).sum())
                      for fp in rows["fwd"].values())
    surv = {"ended_in_window": int(sum(c["ended"] for c in counts.values())), "ended_after_low": ended_after,
            "unknown_type": int(sum(c["drops"].get("not_in_map", 0) for c in counts.values())),
            "not_cs_adrc": int(sum(c["drops"].get("type", 0) for c in counts.values())),
            "renames_stitched": (meta.get("stitch") or {}).get("n_links"),
            "renames_not_stitched": (meta.get("stitch") or {}).get("not_linked"), "cohort": meta.get("cohort")}
    today = names_today(rows, tiers[D.PRIMARY_TIER]["traits"], legs, meta, st=st, sectors=sectors,
                        screen_m=screen_m, etf_m=etf_m, mcap_fn=mcap_fn, scan_path=scan_path, workers=a.workers)
    return {"study": D.STUDY, "script": D.SCRIPT, "prereg": D.PREREG, "prereg_commit": a.prereg_commit,
            "run_date": now_et.date().isoformat(), "as_of": meta["as_of"], "cohort": meta.get("cohort"),
            "family": {"method": "p_times_fixed_size", "size": len(fam), "keys": fam},
            "tiers": tiers, "after_low": after["held"],
            "after_low_hard_hit_high_beta": after["hard_hit_high_beta"],
            "after_low_book_p185": after["book_p185"], "after_low_book_mult": after["book_mult"],
            "contamination": contam, "survivorship": surv, "sim_null": sim,
            "today": {k: today[k] for k in ("read_on", "open_leg", "sentence")}, "_today_file": today,
            "fund": {"status": "not_run"},
            "requests": {"grouped": meta["requests"].get("grouped_fetch"), "types": meta["requests"].get("types_calls"),
                         "calendar": 1, "splits": meta["requests"].get("splits_calls"), "fund": 0},
            "limits": list(S.LIMITS), "attempted_writes": sorted(set(RS.ATTEMPTED)), "counts": counts}


def names_today(rows, traits, legs, meta, *, st, sectors, screen_m, etf_m, mcap_fn, scan_path, workers) -> dict:
    days = st.days
    spy = dict(zip(days, (float(c) for c in st.c[D.row_of(st, D.BENCH, len(days) - 1)])))
    head = S.today_head(meta["as_of"], legs[D.PRIMARY_TIER], spy)
    lists = S.today_lists(traits)
    out = {**head, "lists": lists, "not_advice": "Facts only; not advice.", "names": {}}
    if not lists["selloff_specific"] and not lists["general_trait"]:
        out["note"] = "No trait passed either verdict: no names are listed."
        return out
    tw = {"id": "T:today", "kind": "today", "tier": None, "start": meta["as_of"], "end": None,
          "j": len(days), "t": None, "today": True, "map_date": st.maps[-1]["date"]}
    tr = R.build(st, windows=[tw], maps=st.maps, screen_massive=screen_m, etf_massive=etf_m, sector_map=sectors,
                 mcap_fn=mcap_fn, as_of=meta["as_of"], workers=workers, log=log)
    df = tr["names"]["T:today"]
    scan = _scan(scan_path)
    for nm, dirs in lists.items():
        sel = S.select_names(df, dirs)
        sel = sorted(sel, key=lambda s: -float(df.loc[s, "dvol"] or 0))
        out["names"][nm] = [{"sym": s, "dvol": df.loc[s, "dvol"],
                             **{k: bool(S.on_side(df.loc[[s]], k, d)[0]) for k, d in dirs.items()},
                             "scan": scan.get(s, "not in the scan")} for s in sel]
    out["scan_generated_at"] = scan.get("_generated_at")
    return out


def _scan(path=None) -> dict:
    p = Path(path) if path else Path.home() / ".cheetah" / "scans" / "latest.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                              # noqa: BLE001
        return {}
    out = {}
    for r in d.get("all_results") or []:
        s = str(r.get("symbol") or "").upper()
        stg = r.get("stage") or {}
        out[D.massive_spelling(s)] = {"stage": stg.get("stage"), "label": stg.get("label"),
                                      "as_of_close": r.get("as_of_close")}
    ga = d.get("generated_at")
    if isinstance(ga, (int, float)):
        out["_generated_at"] = datetime.fromtimestamp(ga, tz=D.ET).isoformat()
    return out


def write_results(art: dict, out: Path) -> None:
    today = art.pop("_today_file", None)
    (out / "resil_traits_measured.json").write_text(S.dumps(art) + "\n", encoding="utf-8")
    (out / "tables.json").write_text(S.dumps(art["tiers"]) + "\n", encoding="utf-8")
    (out / "today_names.json").write_text(S.dumps(today or {}) + "\n", encoding="utf-8")
    (out / "report_tables.md").write_text(S.report_tables(art), encoding="utf-8")
    (out / "measured_literal.json").write_text(S.dumps(S.measured_literal(art)) + "\n", encoding="utf-8")


def _etf_set(screen):
    from chart_maps import resiliency_tab as RES
    return RES._etf_set(screen)


def _sector_map():
    from sepa import longterm
    return longterm._sector_map()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main(argv=None, *, now: Optional[datetime] = None, block=True, **kw) -> int:
    a = parse_args(argv)
    now_et = D.now_et(now)
    if D.refuse_now(now_et, a.force_window):
        return _refuse(f"{now_et:%H:%M} ET is inside 09:00-16:30 ET; pass --force-window to override")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if block:
        RS.block_writes()
    if a.stage == "smoke":
        return stage_smoke(a, out, **kw)
    if a.stage == "fetch":
        return stage_fetch(a, out, now_et, **kw)
    if a.stage == "analyse":
        return stage_analyse(a, out, now_et, **kw)
    if a.stage == "fund":
        if not (a.prereg_commit or "").strip():
            return _refuse("fund needs --prereg-commit")
        if not (out / "rows.pkl").exists():
            return _refuse("fund needs rows.pkl - run analyse first")
        return _refuse("the fund stage (resil_traits_fund.py) is not built in this package")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
