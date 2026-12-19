"""🏆 Big winners — the offline job (spec 3.5, 2026-12-18). `python -m sepa.big_winners_job`

Fetches fresh, adjusted, closed 3-year daily frames for today's broad universe + the recorded delisted names (nothing is
written to any price cache), cuts each frame at its last dark hole (`big_winners.cut_dark_head`), replays every session
of the year it has not stored yet through the scan's own engines (`big_winners.replay`), stores one membership doc per
session and one built payload per year (`big_winners_store`), and logs one line.

Refusals (exit code 0 on every one: a cron line must not page on a closed day or a refused window):
* `refused_rth` — 09:30 ≤ ET < 16:05 on a market day, checked at the start AND re-checked during the fetch, during
  the replay and before the write [C12b]. No flag lifts it.
* `fetch_failed` — `fetch_health` [C6]: the benchmark is missing / not on the as-of session, under
  `FETCH_MIN_OK_FRAC` of the names came back, or under `FETCH_MIN_OK_FRAC` of the names alive on the previous session
  carry the as-of bar.
* `bad_from` — `--from` after the as-of session.
Nothing is written on any refusal.

Fork [C12a]: only `--rebuild --procs N>1` forks, and it does so BEFORE the first store read. Every other mode replays
in-process. Stamps [C5]: a doc is `nightly` only when the run is in nightly mode, the doc is the as-of session and the
run's own ET date is the as-of session; everything else is `rebuild`. `--from` / `--rebuild` never replace a stored
`nightly` doc of the current replay version unless `--force`.

The job never reads or writes `price_cache`, `candidate_snapshots`, `chart_maps_membership` or the scans volume
(it reads the latest scan file once, only for the live row count beside the replay's, note 5).
"""
from __future__ import annotations

import argparse
import json
import logging
import resource
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

from sepa import big_winners as BW
from sepa import big_winners_store as BWS
from sepa import prices, symbols

log = logging.getLogger("sepa.big_winners_job")

ET = ZoneInfo("America/New_York")
BENCH = "SPY"
FETCH_MIN_OK_FRAC = 0.9                 # TRANSPORT refusal floor — typed, HIS CALL 12 (measured 0.9982 / 0.9997)


# ---------------------------------------------------------------------------
# clock
# ---------------------------------------------------------------------------
def _et(now) -> datetime:
    """`now` as an ET wall-clock datetime (a naive value is read as ET)."""
    if now is None:
        return datetime.now(ET)
    if isinstance(now, pd.Timestamp):
        now = now.to_pydatetime()
    if now.tzinfo is None:
        return now.replace(tzinfo=ET)
    return now.astimezone(ET)


def _closed_reason(now_et: datetime):
    from market_hours.gate import closed_reason
    return closed_reason(now_et)


def busy_window(now_et) -> bool:
    """True on a market day between the open (`ET_RTH_OPEN`) and the close confirmation (`CLOSE_CONFIRM_AT`)."""
    from daytrading.data import ET_RTH_OPEN
    from supply_demand.key_levels import CLOSE_CONFIRM_AT
    n = _et(now_et)
    if _closed_reason(n) is not None:
        return False
    t = n.time().replace(tzinfo=None)
    return ET_RTH_OPEN <= t < CLOSE_CONFIRM_AT


def last_closed_session(now_et) -> date:
    """Today when it is a market day and the close is confirmed, else the market day before today."""
    from supply_demand.key_levels import CLOSE_CONFIRM_AT, prev_market_day
    n = _et(now_et)
    today = n.date()
    if _closed_reason(n) is None and n.time().replace(tzinfo=None) >= CLOSE_CONFIRM_AT:
        return today
    return prev_market_day(today)


def stamp(doc_date: str, *, asof: date, run_date: date, mode: str) -> str:
    """[C5] "nightly" ONLY for the as-of session, read in nightly mode on the as-of session's own ET date."""
    a = asof.isoformat()
    if mode == "nightly" and str(doc_date) == a and run_date.isoformat() == a:
        return "nightly"
    return "rebuild"


# ---------------------------------------------------------------------------
# fetch
# ---------------------------------------------------------------------------
def _default_frame_fn(asof: date):
    now = pd.Timestamp(asof) + pd.Timedelta(days=1)       # closed_daily_frame drops the bar dated `now`

    def fn(s):
        return prices.closed_daily_frame(s, now=now, period=BW.FRAME_PERIOD, use_cache=False)
    return fn


def fetch_frames(names, *, asof: date, workers: int = 8, frame_fn=None, stop=None) -> Optional[tuple]:
    """`(frames, cuts)`; None when `stop()` answered True (pending work cancelled). Every kept frame went through
    `cut_dark_head` [C1]; `cuts = {sym: info}`. A name whose fetch raised or came back empty is simply absent.
    Both dicts are keyed by `symbols.resolve(name)`, the key the rows use: a renamed universe name (a `RENAMES` key)
    lands under its new symbol on the run that first replays it. When the old and the new symbol both came back,
    the frame fetched under the new symbol itself wins."""
    fn = frame_fn or _default_frame_fn(asof)
    frames: dict = {}
    cuts: dict = {}
    names = list(dict.fromkeys(names))
    if not names:
        return frames, cuts

    def one(s):
        try:
            return s, fn(s)
        except Exception:                                       # noqa: BLE001
            return s, None

    ex = ThreadPoolExecutor(max_workers=max(1, int(workers)))
    try:
        futs = [ex.submit(one, s) for s in names]
        for fut in as_completed(futs):
            if stop is not None and stop():
                ex.shutdown(wait=False, cancel_futures=True)
                return None
            s, df = fut.result()
            if df is None or getattr(df, "empty", True):
                continue
            kept, info = BW.cut_dark_head(df)
            if kept is None or len(kept) == 0:
                continue
            key = symbols.resolve(s)
            if key != s and key in frames:
                continue
            frames[key] = kept
            cuts.pop(key, None)
            if info is not None:
                cuts[key] = info
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    return frames, cuts


def _days(df) -> list[str]:
    return [d.strftime("%Y-%m-%d") for d in prices._day_index(df)]


def fetch_health(frames: dict, names: list, *, asof: date) -> dict:
    """[C6] ok False when the benchmark is missing / not on `asof`, when under `FETCH_MIN_OK_FRAC` of the names came
    back, or when under `FETCH_MIN_OK_FRAC` of the names alive on the benchmark's previous session carry the `asof`
    bar (none alive -> refuse)."""
    a = asof.isoformat()
    out = {"ok": False, "why": None, "got_frac": None, "fresh_frac": None, "alive": 0, "fresh": 0}
    spy = frames.get(BENCH)
    if spy is None or len(spy) == 0:
        out["why"] = "no_benchmark"
        return out
    bdays = _days(spy)
    if bdays[-1] != a:
        out["why"] = "benchmark_not_asof"
        return out
    n = len(list(dict.fromkeys(names)))
    got = len(frames) / n if n else 0.0
    out["got_frac"] = round(got, 4)
    if got < FETCH_MIN_OK_FRAC:
        out["why"] = "thin"
        return out
    before = [d for d in bdays if d < a]
    prev = before[-1] if before else None
    alive = fresh = 0
    if prev is not None:
        for df in frames.values():
            if df is None or len(df) == 0:
                continue
            days = _days(df)
            if prev in set(days):
                alive += 1
                if days[-1] == a:
                    fresh += 1
    out["alive"], out["fresh"] = alive, fresh
    if alive == 0:
        out["why"] = "not_fresh"
        out["fresh_frac"] = 0.0
        return out
    ff = fresh / alive
    out["fresh_frac"] = round(ff, 4)
    if ff < FETCH_MIN_OK_FRAC:
        out["why"] = "not_fresh"
        return out
    out["ok"] = True
    return out


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _peak_rss_mb() -> dict:
    div = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0       # bytes on macOS, KiB on Linux

    def one(who):
        try:
            return round(resource.getrusage(who).ru_maxrss / div, 1)
        except Exception:                                       # noqa: BLE001
            return None
    return {"self": one(resource.RUSAGE_SELF), "children": one(resource.RUSAGE_CHILDREN)}


def _timed(fn, acc: list):
    """`fn` wrapped so its wall time adds into acc[0]; exceptions pass through untouched."""
    if fn is None:
        return None

    def w(*a, **k):
        t = time.time()
        try:
            return fn(*a, **k)
        finally:
            acc[0] += time.time() - t
    return w


def _since_iso(since) -> Optional[str]:
    if since is None or since == "":
        return None
    if isinstance(since, datetime):
        return since.date().isoformat()
    if isinstance(since, date):
        return since.isoformat()
    return date.fromisoformat(str(since)).isoformat()


def _live_rows_n(live_rows_fn, asof: date) -> Optional[int]:
    """[C10] len(all_results) of the latest scan, ONLY when that scan's ET date is `asof`."""
    try:
        if live_rows_fn is None:
            from sepa import scanner
            live_rows_fn = scanner.load_latest
        scan = live_rows_fn()
        if not isinstance(scan, dict):
            return None
        ts = scan.get("generated_at")
        if not ts:
            return None
        if datetime.fromtimestamp(float(ts), ET).date() != asof:
            return None
        rows = scan.get("all_results")
        return len(rows) if isinstance(rows, list) else None
    except Exception:                                           # noqa: BLE001
        return None


def _members(doc: Optional[dict]) -> set:
    if not doc:
        return set()
    out = set()
    for k in BW.LISTS:
        for s in doc.get(k) or []:
            if s:
                out.add(symbols.resolve(str(s)))
    return out


def _date_of(doc: dict) -> str:
    return str(doc.get("date") or doc.get("_id"))


def _log(summary: dict) -> None:
    slim = {k: v for k, v in summary.items() if k != "show"}
    try:
        log.info("big_winners_job %s", json.dumps(slim, default=str, sort_keys=True))
    except Exception as exc:                                    # noqa: BLE001
        log.info("big_winners_job state=%s (log encode %s)", summary.get("state"), type(exc).__name__)


def _refused(at: str, t0: float) -> dict:
    out = {"state": "refused_rth", "at": at, "timings": {"total": round(time.time() - t0, 2)}}
    _log(out)
    return out


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------
def run(now=None, *, clock=None, year=None, rebuild=False, since=None, force=False, procs=1, workers=8, dry=False,
        show=(), frame_fn=None, universe_fn=None, splits_fn=None, adjusted_fn=None, replay_fn=None,
        live_rows_fn=None, db=None) -> dict:
    t0 = time.time()
    if clock is None:
        clock = (lambda: _et(now)) if now is not None else (lambda: datetime.now(ET))

    def busy() -> bool:
        return busy_window(clock())

    # 1. the window, at the start — no flag lifts it
    if busy():
        return _refused("start", t0)

    # 2. as-of + year
    asof = last_closed_session(clock())
    year = int(year or asof.year)
    try:
        since_iso = _since_iso(since)
    except ValueError:
        out = {"state": "bad_from", "from": str(since), "asof": asof.isoformat()}
        _log(out)
        return out
    mode = "rebuild" if (rebuild or since_iso) else "nightly"
    if since_iso and since_iso > asof.isoformat():
        out = {"state": "bad_from", "from": since_iso, "asof": asof.isoformat()}
        _log(out)
        return out

    # 3. names (NO store read yet)
    if universe_fn is None:
        from sepa import universe
        universe_fn = universe.load_universe
    from sepa import scanner
    names = list(dict.fromkeys([str(s) for s in (list(universe_fn(BW.UNIVERSE_MODE) or [])
                                                 + list(symbols.DELISTED.keys())
                                                 + list(scanner._BENCHMARKS))]))

    # 4. fetch + health
    t = time.time()
    got = fetch_frames(names, asof=asof, workers=workers, frame_fn=frame_fn, stop=busy)
    if got is None:
        return _refused("fetch", t0)
    frames, cuts = got
    t_fetch = time.time() - t
    health = fetch_health(frames, names, asof=asof)
    if not health["ok"]:
        out = {"state": "fetch_failed", "why": health["why"], "health": health, "asof": asof.isoformat(),
               "names": len(names), "frames": len(frames)}
        _log(out)
        return out

    # 5. sessions + carry
    sessions = list(BW.sessions_of(frames[BENCH], year, asof))
    carry = BW.carry_session(frames[BENCH], year)
    dates = ([carry] if carry else []) + sessions
    if replay_fn is None:
        replay_fn = BW.replay

    # 6. the ONE fork, before the first store read [C12a]
    fresh: dict = {}
    t_replay = 0.0
    if rebuild and int(procs) > 1 and dates:
        t = time.time()
        r = replay_fn(frames, list(dates), procs=int(procs), stop=busy)
        t_replay += time.time() - t
        if r is None:
            return _refused("replay", t0)
        fresh.update({_date_of(d): d for d in r})

    # 7. first store read
    if not dry and BWS._db(db) is None:
        out = {"state": "store_down", "asof": asof.isoformat()}
        _log(out)
        return out
    stored = BWS.load_sessions(year, db=db)
    carry_stored = BWS.load_session(carry, db=db) if carry else None
    prior = BWS.load_built(year, db=db)

    # 8. the small second fetch: names stored as members that have no frame (left the universe)
    extra = sorted((set().union(*[_members(d) for d in stored]) | _members(carry_stored)) - set(frames))
    if extra:
        t = time.time()
        got2 = fetch_frames(extra, asof=asof, workers=workers, frame_fn=frame_fn, stop=busy)
        t_fetch += time.time() - t
        if got2 is None:
            return _refused("fetch", t0)
        frames.update(got2[0])
        cuts.update(got2[1])

    # 9. what to replay
    by_date = {_date_of(d): d for d in stored}
    if carry_stored is not None:
        by_date[carry] = carry_stored

    def current(d):
        doc = by_date.get(d)
        return doc is not None and doc.get("v") == BW.REPLAY_VERSION

    if mode == "nightly":
        todo = [d for d in dates if not current(d)]
        skipped = []
    else:
        wanted = [d for d in dates if (rebuild or not current(d) or (since_iso and d >= since_iso))]
        skipped = [d for d in wanted if current(d) and by_date[d].get("by") == "nightly" and not force]
        todo = [d for d in wanted if d not in set(skipped)]
    rest = [d for d in todo if d not in fresh]
    if rest:
        t = time.time()
        r = replay_fn(frames, rest, procs=1, stop=busy)
        t_replay += time.time() - t
        if r is None:
            return _refused("replay", t0)
        fresh.update({_date_of(d): d for d in r})
    missing = [d for d in todo if d not in fresh]
    if missing:
        log.warning("big_winners_job: replay returned no doc for %d session(s)", len(missing))
        todo = [d for d in todo if d in fresh]

    # 10. the window, once more, before any write
    if busy():
        return _refused("write", t0)

    # 11. stamp + save
    run_date = _et(clock()).date()
    built_at = time.time()
    new_docs = {}
    saved_ok = 0
    replaced = 0
    for d in sorted(todo):
        by = stamp(d, asof=asof, run_date=run_date, mode=mode)
        doc = BWS.stamped(fresh[d], by=by, built_at=built_at)
        new_docs[d] = doc
        old = by_date.get(d)
        if old is not None and old.get("by") == "nightly":
            replaced += 1
        if not dry and BWS.save_session(doc, by=by, db=db):
            saved_ok += 1

    # 12. build
    merged = {**{_date_of(d): d for d in stored}, **{d: v for d, v in new_docs.items() if d[:4] == str(year)}}
    year_docs = [merged[d] for d in sorted(merged)]
    carry_doc = new_docs.get(carry) if carry in new_docs else carry_stored
    live_rows_n = _live_rows_n(live_rows_fn, asof)
    if splits_fn is None:
        from chart_maps.drop10_tab import fetch_splits_strict
        splits_fn = fetch_splits_strict
    if adjusted_fn is None:
        from chart_maps.tvc_bars import adjusted_check
        adjusted_fn = adjusted_check
    split_acc = [0.0]
    t = time.time()
    payload = BW.build_payload(year_docs, frames, year=year, asof=asof.isoformat(), built_at=int(built_at),
                               etfs=set(_etfs()), delisted_n=len(symbols.DELISTED),
                               splits_fn=_timed(splits_fn, split_acc), adjusted_fn=_timed(adjusted_fn, split_acc),
                               carry_doc=carry_doc, prior=prior, cut_n=len(cuts), live_rows_n=live_rows_n)
    t_build = time.time() - t
    built_ok = (not dry) and BWS.save_built(year, payload, db=db)

    # 13. summary
    last = year_docs[-1] if year_docs else {}
    prev = year_docs[-2] if len(year_docs) > 1 else {}
    rows = payload.get("rows") or []
    show_out = {}
    for s in show or ():
        key = str(s).strip().upper()
        want = {key, symbols.resolve(key)}
        show_out[key] = next((r for r in rows if r.get("symbol") in want), None)
    if dry:
        state = "dry"
    elif saved_ok == len(todo) and built_ok:
        state = "written"
    else:
        state = "write_failed"
    out = {
        "state": state, "year": year, "asof": asof.isoformat(), "mode": mode, "sessions": len(sessions),
        "carry_session": carry, "replayed": len(todo), "skipped_nightly": len(skipped),
        "recordings_replaced": replaced, "saved": {"sessions": saved_ok, "built": bool(built_ok)},
        "timings": {"fetch": round(t_fetch, 2), "replay": round(t_replay, 2), "build": round(t_build, 2),
                    "splits": round(split_acc[0], 2), "total": round(time.time() - t0, 2)},
        "peak_rss_mb": _peak_rss_mb(), "frames": len(frames), "names": len(names),
        "health": {"got_frac": health["got_frac"], "fresh_frac": health["fresh_frac"]},
        "cut": {"n": len(cuts), "names": sorted(cuts)},
        "drift": {"pool": last.get("pool"), "rows": last.get("rows"),
                  "pool_prev": prev.get("pool"), "rows_prev": prev.get("rows")},
        "live_rows_n": live_rows_n,
        "base": payload.get("base"), "show": show_out,
    }
    _log(out)
    return out


def _etfs():
    from sepa.etf_universe import ETF_UNIVERSE
    return ETF_UNIVERSE


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m sepa.big_winners_job")
    ap.add_argument("--year", type=int, default=None)
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--from", dest="since", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--procs", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--show", nargs="+", default=[])
    args = ap.parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        out = run(year=args.year, rebuild=args.rebuild, since=args.since, force=args.force, procs=args.procs,
                  workers=args.workers, dry=args.dry, show=tuple(args.show))
    except Exception as exc:                                    # noqa: BLE001
        log.error("big_winners_job failed: %s", type(exc).__name__)
        return 1
    if args.show:
        print(json.dumps(BW.scrub(out.get("show") or {}), default=str, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
