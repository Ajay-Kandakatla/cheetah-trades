"""Probe the 📝 surge and breakout notes on the 🏎️ Dual Momentum tab. READ-ONLY.

The re-runnable check behind the "measured with the shipped module" tables in
`docs/chart_maps/dm_surge_notes_2026_12_20.md` (spec WP `docs-probe`). Run it in
a THROWAWAY container only, with the worktree's `backend` mounted READ-ONLY,
never in the live api / cron / frontend containers, never during 09:30-16:05 ET
on a weekday (the script refuses to start then):

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -e DM_SURGE_PROBE_OUT=/out \\
      -v <worktree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \\
      -v <outdir>:/out -w /out cheetah-api:latest python -u /app/scripts/dm_surge_notes_probe.py

READ-ONLY BY CONSTRUCTION, the `fallen_tab_probe.py` recipe, IMPORTED (not
copied) and set up BEFORE any app import can connect: every pymongo write method
is a recorded no-op, every socket connect other than the Mongo host is refused
and recorded, `prices.bulk_snapshot` -> {} and `prices.load_prices` -> the cached
frame only.

What it does, for each MODE ("without" = `DMT._surge_notes` stubbed to return
None, then "with" = the shipped `dm_surges.build`): ONE cold memo build
(`DMT.cached_or_warm(sync=True)`, timed), then `board.board(tab="dual_momentum",
limit=LIMIT_MAX, days=D)` RUNS times at D = 130 and D = 252 (each timed, each
serialised the way `JSONResponse` serialises it, with `allow_nan=False`).

Writes, under $DM_SURGE_PROBE_OUT (default /out):
  dm_surge_probe_summary.json  timings (build steps, median request ms each way
                               and the difference), payload bytes each way and
                               the growth %, the allow_nan result, the spec §1.4 B
                               counts re-read from the shipped module, attempted
                               writes, refused connects, the verdict;
  dm_surge_sls_ntsk.json       the SLS and NTSK tile blocks + their dm_* markers;
  pool.json                    the 80 pool symbols + each tile's drawn window
                               (read by `dm_surge_notes_placebo.py`);
  dm_surge_tab_3tiles.json     a 3-tile payload (NTSK, SLS, one more) for the
                               FE fixture `dm_surge_tab_2026_12_20.json`.

EXIT CODES (the probe's own test — `--self-test` checks the verdict logic):
  0  every check passed;
  1  a NaN in a served payload, a data write beyond the baseline, a refused connect, or the
     with-notes payload more than PAYLOAD_BUDGET_PCT above the without-notes
     payload at either window;
  2  refused to start inside 09:30-16:05 ET on a weekday;
  3  `chart_maps.dm_surges` is not importable yet (the doc tables stay PENDING).

`PAYLOAD_BUDGET_PCT` is an engineering tripwire, not a rule (spec §4 C6: the
before-build estimate was +21.2%). Over budget -> lower `NOTE_ITEMS_MAX`; never
drop the gap line.

Index creation (`create_index` / `create_indexes`) is a recorded no-op the
connection helpers call on connect; it is reported but is not a data write. The
board path on main already attempts a write with the notes stubbed (measured
2026-12-20 in the harness smoke run: `chart_maps_membership.replace_one`, the
membership snapshot) — the without-notes mode's data writes are the BASELINE;
any data write of the with-notes mode beyond it (per `collection.method`, by
count) fails the probe. Both lists are printed.

Not a study: counts, sizes and timings; the placebo is
`dm_surge_notes_placebo.py`. UNMEASURED.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import fallen_tab_probe as FTP                                    # noqa: E402  (the harness, by import)

ET = ZoneInfo("America/New_York")
OUT = Path(os.environ.get("DM_SURGE_PROBE_OUT", "/out"))
PAYLOAD_BUDGET_PCT = 25.0          # engineering tripwire, NOT a rule (spec §4 WP docs-probe, C6)
RUNS = 5                           # requests per mode and window (spec: "five times")
WINDOWS = (130, 252)               # board BARS_DEFAULT and the Window dropdown's 1 year
SPOT = ("SLS", "NTSK")             # the names the ask itself gives
RTH_START = dtime(9, 30)           # the "heavy runs never during the session" rule
RTH_END = dtime(16, 5)
INDEX_METHODS = ("create_index", "create_indexes")
DM_KINDS = ("dm_surge", "dm_event", "dm_breakout")

EXIT_OK, EXIT_FAIL, EXIT_RTH, EXIT_PENDING = 0, 1, 2, 3


# ---------------------------------------------------------------------------
# pure helpers (exercised by --self-test)
# ---------------------------------------------------------------------------
def in_rth(now: datetime) -> bool:
    """True inside 09:30-16:05 ET on a weekday."""
    now = now.astimezone(ET) if now.tzinfo else now.replace(tzinfo=ET)
    return now.weekday() < 5 and RTH_START <= now.time() < RTH_END


def dumps_api(obj) -> tuple:
    """(bytes, nan_free) — serialised the way FastAPI's JSONResponse does
    (ensure_ascii=False, allow_nan=False, compact separators)."""
    try:
        txt = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return txt.encode("utf-8"), True
    except ValueError:
        txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
        return txt.encode("utf-8"), False
    except TypeError:                     # a value JSONResponse cannot serialise = a 500 too
        txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
        return txt.encode("utf-8"), False


def growth_pct(with_bytes, without_bytes):
    """Payload growth in %, or None when the without-notes size is unusable."""
    try:
        w, wo = float(with_bytes), float(without_bytes)
    except (TypeError, ValueError):
        return None
    if wo <= 0:
        return None
    return (w / wo - 1.0) * 100.0


def data_writes(attempted) -> list:
    """Attempted writes that are not index creation."""
    return [a for a in (attempted or []) if str(a).rsplit(".", 1)[-1] not in INDEX_METHODS]


def new_writes(attempted, baseline=()) -> list:
    """Data writes of the with-notes mode beyond the without-notes BASELINE, per
    `collection.method` (a write the board already makes with the notes stubbed —
    e.g. the membership snapshot — is the baseline; one more is the notes')."""
    from collections import Counter
    extra = Counter(data_writes(attempted))
    extra.subtract(Counter(data_writes(baseline)))
    return sorted(k for k, n in extra.items() if n > 0)


def verdict(*, nan_free: dict, attempted, refused, growth: dict, baseline=(),
            budget: float = PAYLOAD_BUDGET_PCT) -> tuple:
    """(exit code, [reasons]). `nan_free` = {label: bool}; `growth` = {window: % or None};
    `attempted` = the with-notes mode's writes, `baseline` = the without-notes mode's."""
    reasons = []
    for label, ok in sorted((nan_free or {}).items()):
        if ok is not True:
            reasons.append(f"NaN or non-JSON value in {label}")
    w = new_writes(attempted, baseline)
    if w:
        reasons.append(f"attempted data write(s) beyond the without-notes baseline: {w[:10]}")
    if refused:
        reasons.append(f"{len(refused)} refused connect(s): {list(refused)[:10]}")
    for win, g in sorted((growth or {}).items()):
        if g is None:
            reasons.append(f"payload growth unreadable at days={win}")
        elif g > budget:
            reasons.append(f"payload growth {g:.1f}% > PAYLOAD_BUDGET_PCT {budget:g}% at days={win}")
    return (EXIT_FAIL if reasons else EXIT_OK), reasons


def _median(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return statistics.median(xs) if xs else None


def self_test() -> int:
    """The probe's own exit-code checks — every NEGATIVE case must fail."""
    ok_nan = {"with_130": True, "without_130": True}
    cases = [
        ("clean", dict(nan_free=ok_nan, attempted=[], refused=[], growth={130: 21.2, 252: 18.0}),
         EXIT_OK),
        ("index no-op only", dict(nan_free=ok_nan, attempted=["x.create_index", "y.create_indexes"],
                                  refused=[], growth={130: 1.0}), EXIT_OK),
        ("at the budget", dict(nan_free=ok_nan, attempted=[], refused=[],
                               growth={130: PAYLOAD_BUDGET_PCT}), EXIT_OK),
        ("NEG NaN", dict(nan_free={"with_130": False}, attempted=[], refused=[],
                         growth={130: 1.0}), EXIT_FAIL),
        ("NEG nan_free missing value", dict(nan_free={"with_252": None}, attempted=[], refused=[],
                                            growth={130: 1.0}), EXIT_FAIL),
        ("NEG data write", dict(nan_free=ok_nan, attempted=["earnings_calendar.replace_one"],
                                refused=[], growth={130: 1.0}), EXIT_FAIL),
        ("baseline write matched", dict(nan_free=ok_nan,
                                        attempted=["chart_maps_membership.replace_one"] * 2,
                                        baseline=["chart_maps_membership.replace_one"] * 2,
                                        refused=[], growth={130: 1.0}), EXIT_OK),
        ("NEG one write more than the baseline", dict(
            nan_free=ok_nan, attempted=["chart_maps_membership.replace_one"] * 3,
            baseline=["chart_maps_membership.replace_one"] * 2, refused=[], growth={130: 1.0}),
         EXIT_FAIL),
        ("NEG a new collection written", dict(
            nan_free=ok_nan, attempted=["chart_maps_membership.replace_one", "dm_surges.insert_one"],
            baseline=["chart_maps_membership.replace_one"], refused=[], growth={130: 1.0}),
         EXIT_FAIL),
        ("NEG refused connect", dict(nan_free=ok_nan, attempted=[],
                                     refused=["('1.2.3.4', 443)"], growth={130: 1.0}), EXIT_FAIL),
        ("NEG over budget", dict(nan_free=ok_nan, attempted=[], refused=[],
                                 growth={130: 10.0, 252: PAYLOAD_BUDGET_PCT + 0.01}), EXIT_FAIL),
        ("NEG growth unreadable", dict(nan_free=ok_nan, attempted=[], refused=[],
                                       growth={130: None}), EXIT_FAIL),
    ]
    bad = []
    for name, kw, want in cases:
        got, why = verdict(**kw)
        if got != want:
            bad.append(f"{name}: exit {got}, want {want} ({why})")
    checks = [
        ("dumps_api NaN", dumps_api({"x": float("nan")})[1] is False),
        ("dumps_api inf", dumps_api({"x": float("inf")})[1] is False),
        ("dumps_api clean", dumps_api({"x": 1.5, "s": "📝 −"})[1] is True),
        ("dumps_api utf-8 bytes", dumps_api({"s": "−"})[0] == '{"s":"−"}'.encode("utf-8")),
        ("growth", abs(growth_pct(121, 100) - 21.0) < 1e-9),
        ("NEG growth zero base", growth_pct(10, 0) is None),
        ("NEG growth junk", growth_pct(None, 10) is None),
        ("rth Fri 10:00", in_rth(datetime(2026, 12, 18, 10, 0, tzinfo=ET)) is True),
        ("rth Fri 16:04", in_rth(datetime(2026, 12, 18, 16, 4, tzinfo=ET)) is True),
        ("NEG rth Fri 16:05", in_rth(datetime(2026, 12, 18, 16, 5, tzinfo=ET)) is False),
        ("NEG rth Fri 09:29", in_rth(datetime(2026, 12, 18, 9, 29, tzinfo=ET)) is False),
        ("NEG rth Sun 11:00", in_rth(datetime(2026, 12, 20, 11, 0, tzinfo=ET)) is False),
        ("data_writes", data_writes(["a.create_index", "b.update_one"]) == ["b.update_one"]),
        ("new_writes", new_writes(["a.x", "a.x", "b.y"], ["a.x"]) == ["a.x", "b.y"]),
        ("NEG new_writes index only", new_writes(["a.create_index"], []) == []),
        ("median", _median([3, 1, 2, None]) == 2),
        ("NEG median empty", _median([]) is None),
    ]
    bad += [name for name, passed in checks if not passed]
    print(json.dumps({"self_test": "fail" if bad else "pass", "cases": len(cases) + len(checks),
                      "failed": bad}, ensure_ascii=False, indent=2))
    return EXIT_FAIL if bad else EXIT_OK


# ---------------------------------------------------------------------------
# reads off the served payload and the memo (pure over dicts)
# ---------------------------------------------------------------------------
def _tile_marks(tile: dict) -> dict:
    out = {k: 0 for k in DM_KINDS}
    for m in tile.get("markers") or []:
        k = (m or {}).get("kind")
        if k in out:
            out[k] += 1
    return out


def window_counts(board_out: dict) -> dict:
    """Per-tile marks and surge placement in the drawn window (spec §1.4 B rows)."""
    tiles = board_out.get("tiles") or []
    per = {k: [] for k in DM_KINDS}
    in_win = left_into = left_only = 0
    no_note = 0
    marker_keys_ok = True
    for t in tiles:
        marks = _tile_marks(t)
        for k in DM_KINDS:
            per[k].append(marks[k])
        if marks["dm_surge"] == 0:
            no_note += 1
        for m in t.get("markers") or []:
            if (m or {}).get("kind") in DM_KINDS and set(m) != {"date", "kind"}:
                marker_keys_ok = False
        blk = t.get("dm_surges") or {}
        bars = t.get("bars") or []
        first_bar = str((bars[0] or {}).get("t") or "")[:10] if bars else ""
        for r in blk.get("runs") or []:
            if r.get("in_window"):
                in_win += 1
            elif first_bar and str(r.get("high_date") or "") >= first_bar:
                left_into += 1
            else:
                left_only += 1
    allm = [sum(per[k][i] for k in DM_KINDS) for i in range(len(tiles))]
    return {
        "tiles": len(tiles),
        "tiles_with_block": sum(1 for t in tiles if t.get("dm_surges")),
        "tiles_with_no_surge_note": no_note,
        "runs_first_session_in_window": in_win,
        "runs_left_running_into_window": left_into,
        "runs_entirely_left": left_only,
        "marks_per_tile": {k: {"median": _median(v), "max": max(v) if v else None,
                               "total": sum(v)} for k, v in per.items()},
        "all_marks_per_tile": {"median": _median(allm), "max": max(allm) if allm else None},
        "dm_marker_keys_exactly_date_kind": marker_keys_ok,
    }


def memo_counts(notes: dict, *, era_start: dict, recent_n: int) -> dict:
    """The §1.4 B role / word / theme / gap rows off the memo's notes (shipped module).
    `era_start` = {SYM: the name's own date `recent_n` closed sessions back}."""
    by_sym = (notes or {}).get("by_sym") or {}
    runs = [(s, r) for s, v in by_sym.items() for r in (v or {}).get("runs") or []]
    per_name = [len((v or {}).get("runs") or []) for v in by_sym.values()]
    bos = [len((v or {}).get("breakouts") or []) for v in by_sym.values()]
    start_kinds: dict = {}
    mark_kinds: dict = {}
    marks_total = 0
    surges_with_mark = 0
    max_marks = 0
    nothing = headline_only = 0
    theme = theme_zero = 0
    gap_bytes = []
    with_gap = 0
    for _s, r in runs:
        k = r.get("start_kind")
        if k:
            start_kinds[k] = start_kinds.get(k, 0) + 1
        items = r.get("items") or []
        more = r.get("items_more") or {}
        dates = {}
        for it in items:
            if it.get("mark"):
                dates.setdefault(it["mark"], it.get("kind"))
        for kind in dates.values():
            mark_kinds[kind] = mark_kinds.get(kind, 0) + 1
        marks_total += len(dates)
        surges_with_mark += bool(dates)
        max_marks = max(max_marks, len(dates))
        if not items and not any((more.get(x) or 0) for x in more):
            nothing += 1
        starts = [it for it in items if it.get("role") == "start"]
        if not k and starts and all(it.get("kind") == "news" for it in starts):
            headline_only += 1
        tn = r.get("theme_note") or ""
        if tn:
            theme += 1
            if tn.endswith("+0%"):
                theme_zero += 1
        gl = r.get("gaps_line") or ""
        if gl:
            with_gap += 1
            gap_bytes.append(len(gl.encode("utf-8")))
    recent = [(s, r) for s, r in runs
              if era_start.get(s) and str(r.get("date") or "") >= era_start[s]]
    return {
        "surges": len(runs),
        "per_name": {"median": _median(per_name), "max": max(per_name) if per_name else None,
                     "names_with_0": sum(1 for n in per_name if n == 0)},
        "still_at_high": sum(1 for _s, r in runs if r.get("open")),
        "start_word": sum(start_kinds.values()), "start_word_by_kind": start_kinds,
        "later_marks": marks_total, "later_marks_by_kind": mark_kinds,
        "surges_with_later_mark": surges_with_mark, "max_later_marks_in_one": max_marks,
        "headline_only_at_start": headline_only, "nothing_on_file": nothing,
        "theme_note": theme, "theme_note_printing_plus0": theme_zero,
        "gap_line": with_gap, "gap_line_bytes_median": _median(gap_bytes),
        "breakouts": {"total": sum(bos), "median": _median(bos), "max": max(bos) if bos else None},
        "served_counts": (notes or {}).get("counts"),
        "sources": (notes or {}).get("sources"),
        "build_ms": (notes or {}).get("build_ms"),
        "recent_sessions": recent_n,
        "recent_surges": len(recent),
        "recent_start_word": sum(1 for _s, r in recent if r.get("start_kind")),
    }


def engine_counts(DS, frames: dict, now_et, split) -> dict:
    """Rows of §1.4 B that live on the engine: fast, long, pre-lookback, rebound (C8),
    full frame vs a 274-bar tail (N1). `DS.find_surges` only."""
    fast = long_ = pre = rebound = 0
    long_sessions = []
    tail_n = DS.LOOKBACK + DS.SURGE_MONTH + 1
    tail_diff = 0
    inside = 0
    n_bo = 0
    t0 = time.perf_counter()
    for s, df in frames.items():
        closed = split(df, now_et)[0] if df is not None else None
        if closed is None or len(closed) < 2:
            continue
        days = [x.strftime("%Y-%m-%d") for x in closed.index]
        closes = [float(x) for x in closed["close"].tolist()]
        runs = DS.find_surges(days, closes)
        allr = DS.find_surges(days, closes, lookback=len(days))
        tail = DS.find_surges(days[-tail_n:], closes[-tail_n:])
        key = lambda r: (r.get("date"), r.get("high_date"), round(float(r.get("pct") or 0), 6))
        if sorted(map(key, runs)) != sorted(map(key, tail)):
            tail_diff += 1
        look_first = days[-min(DS.LOOKBACK, len(days))]
        pre += sum(1 for r in allr if str(r.get("date")) < look_first <= str(r.get("high_date")))
        ix = {d: i for i, d in enumerate(days)}
        for r in runs:
            fast += bool(r.get("fast"))
            if (r.get("sessions") or 0) > DS.SURGE_MONTH:
                long_ += 1
                long_sessions.append(r["sessions"])
            b = ix.get(r.get("base_date"))
            if b is not None and b - DS.SURGE_MONTH >= 0 and r.get("high_close") is not None:
                if float(r["high_close"]) < closes[b - DS.SURGE_MONTH]:
                    rebound += 1
        try:
            from sepa import volume as V
            pts = list(V.breakout_points(closed))
            n_bo += len(pts)
            spans = [(r.get("base_date"), r.get("high_date")) for r in runs]
            inside += sum(1 for p in pts if any(lo and hi and lo <= str(p.get("date")) <= hi
                                                for lo, hi in spans))
        except Exception:                                       # noqa: BLE001
            pass
    return {"fast_member_window": fast, "longer_than_month": long_,
            "longer_sessions_median": _median(long_sessions),
            "longer_sessions_max": max(long_sessions) if long_sessions else None,
            "began_before_lookback_high_inside": pre,
            "high_under_close_month_before_base_C8": rebound,
            "names_full_frame_vs_tail_differ_N1": tail_diff,
            "breakouts_total": n_bo, "breakouts_inside_a_surge": inside,
            "find_surges_ms": round((time.perf_counter() - t0) * 1000.0, 1)}


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------
def _reset_memo(DMT) -> None:
    with DMT._lock:
        DMT._memo.clear()
        DMT._failed.clear()
        DMT._warming.clear()


def _run_mode(BOARD, DMT, now, label: str) -> dict:
    _reset_memo(DMT)
    a0, r0 = len(FTP.ATTEMPTED), len(FTP.REFUSED)
    t0 = time.perf_counter()
    got = DMT.cached_or_warm(now=now, pool_n=BOARD.LIMIT_MAX, sync=True)
    build_s = round(time.perf_counter() - t0, 3)
    entry = got.get("entry") or {}
    res = {"state": got.get("state"), "memo_build_s": build_s,
           "surge_read_ms": entry.get("surge_read_ms"),
           "next_read_ms": entry.get("next_read_ms"),
           "windows": {}, "payloads": {}}
    for days in WINDOWS:
        ms, sizes, nan_ok, last = [], [], True, None
        for _ in range(RUNS):
            t1 = time.perf_counter()
            out = BOARD.board(tab="dual_momentum", limit=BOARD.LIMIT_MAX, days=days)
            ms.append(round((time.perf_counter() - t1) * 1000.0, 1))
            raw, ok = dumps_api(out)
            sizes.append(len(raw))
            nan_ok = nan_ok and ok
            last = out
        res["windows"][days] = {"request_ms": ms, "median_ms": _median(ms),
                                "bytes": sizes[-1], "bytes_stable": len(set(sizes)) == 1,
                                "nan_free": nan_ok,
                                "tiles": len((last or {}).get("tiles") or [])}
        res["payloads"][days] = last
    res["attempted_writes"] = FTP.ATTEMPTED[a0:]
    res["refused_connects"] = FTP.REFUSED[r0:]
    res["entry"] = entry
    print(f"[{label}] memo {build_s}s, " + ", ".join(
        f"days={d}: {w['median_ms']} ms, {w['bytes']} B" for d, w in res["windows"].items()),
        flush=True)
    return res


def _pick_third(tiles: list) -> dict:
    rest = [t for t in tiles if t.get("symbol") not in SPOT]
    for t in rest:
        if not t.get("dm_surges"):
            return t
    for t in rest:
        if not any(r.get("in_window") for r in (t.get("dm_surges") or {}).get("runs") or []):
            return t
    return rest[0] if rest else {}


def _tile_view(t: dict) -> dict:
    return {"symbol": t.get("symbol"), "first_bar": (t.get("bars") or [{}])[0].get("t"),
            "last_bar": (t.get("bars") or [{}])[-1].get("t"), "bars": len(t.get("bars") or []),
            "dm_surges": t.get("dm_surges"),
            "dm_markers": [m for m in t.get("markers") or [] if (m or {}).get("kind") in DM_KINDS]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Probe the DM surge notes (read-only).")
    ap.add_argument("--self-test", action="store_true", help="check the verdict / exit logic only")
    ap.add_argument("--now", default=None, help="ISO datetime in ET for the memo key (default: now)")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()

    wall = datetime.now(ET)
    if in_rth(wall):
        print(f"refused: {wall.isoformat(timespec='minutes')} is inside 09:30-16:05 ET on a weekday")
        return EXIT_RTH

    FTP.block_network()
    FTP.block_writes()
    FTP.stub_providers()

    from chart_maps import board as BOARD
    from chart_maps import dual_momentum_tab as DMT
    from sepa import prices
    from supply_demand.demand_reentry import split_today_partial
    try:
        from chart_maps import dm_surges as DS
    except Exception as exc:                                    # noqa: BLE001
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "dm_surge_probe_summary.json").write_text(json.dumps(
            {"pending": True, "reason": f"chart_maps.dm_surges not importable: {exc}"[:300]}))
        print(f"PENDING: chart_maps.dm_surges not importable ({exc})")
        return EXIT_PENDING
    if not hasattr(DMT, "_surge_notes"):
        print("PENDING: dual_momentum_tab._surge_notes is not wired yet")
        return EXIT_PENDING

    now = (datetime.fromisoformat(args.now).replace(tzinfo=ET) if args.now else wall)
    OUT.mkdir(parents=True, exist_ok=True)
    real = DMT._surge_notes

    DMT._surge_notes = lambda *a, **k: None
    try:
        without = _run_mode(BOARD, DMT, now, "without")
    finally:
        DMT._surge_notes = real
    with_ = _run_mode(BOARD, DMT, now, "with")

    notes = (with_["entry"] or {}).get("surges") or {}
    syms = [str(p.get("symbol") or "").upper() for p in (with_["entry"] or {}).get("picks") or []]
    frames = prices.bulk_cached_frames(syms)
    eng = engine_counts(DS, frames, now, split_today_partial)
    recent_n = 3 * DS.SURGE_MONTH
    era_start = {}
    for s, df in frames.items():
        closed = split_today_partial(df, now)[0] if df is not None else None
        if closed is not None and len(closed):
            era_start[s] = closed.index[-min(recent_n, len(closed))].strftime("%Y-%m-%d")
    mc = memo_counts(notes, era_start=era_start, recent_n=recent_n)

    growth = {d: growth_pct(with_["windows"][d]["bytes"], without["windows"][d]["bytes"])
              for d in WINDOWS}
    nan_free = {f"{m}_{d}": r["windows"][d]["nan_free"]
                for m, r in (("without", without), ("with", with_)) for d in WINDOWS}
    notes_raw, notes_ok = dumps_api(notes)
    nan_free["memo_notes"] = notes_ok
    attempted = without["attempted_writes"] + with_["attempted_writes"]
    baseline_w = without["attempted_writes"]
    refused = without["refused_connects"] + with_["refused_connects"]

    p130 = with_["payloads"][WINDOWS[0]]
    p252 = with_["payloads"][WINDOWS[-1]]
    tiles130 = p130.get("tiles") or []
    by130 = {t.get("symbol"): t for t in tiles130}
    by252 = {t.get("symbol"): t for t in p252.get("tiles") or []}
    spot = {s: {"days_130": _tile_view(by130[s]) if s in by130 else None,
                "days_252": _tile_view(by252[s]) if s in by252 else None} for s in SPOT}
    FTP._dump(OUT / "dm_surge_sls_ntsk.json", spot)

    pool = {"syms": [t.get("symbol") for t in tiles130] or syms,
            "as_of": notes.get("as_of"), "now": now.isoformat(),
            "win": {t.get("symbol"): [str((t.get("bars") or [{}])[0].get("t") or "")[:10],
                                      len(t.get("bars") or [])] for t in tiles130}}
    FTP._dump(OUT / "pool.json", pool)

    three = [by130[s] for s in ("NTSK", "SLS") if s in by130]
    third = _pick_third(tiles130)
    if third:
        three.append(third)
    fixture = {k: v for k, v in p130.items() if k != "tiles"}
    fixture["tiles"] = three
    fixture_ok = FTP._dump(OUT / "dm_surge_tab_3tiles.json", fixture)
    nan_free["fixture"] = fixture_ok

    code, reasons = verdict(nan_free=nan_free, attempted=with_["attempted_writes"],
                            baseline=baseline_w, refused=refused, growth=growth)
    summary = {
        "now": now.isoformat(), "wall": wall.isoformat(timespec="seconds"),
        "as_of": notes.get("as_of"), "lookback_bars": notes.get("lookback_bars"),
        "constants": {k: getattr(DS, k, None) for k in (
            "SURGE_MIN_PCT", "SURGE_WEEK", "SURGE_MONTH", "LOOKBACK", "TAG_BEFORE",
            "NOTE_ITEMS_MAX", "EVENT_MARKS", "THEME_TAG_CUT")},
        "word_kinds": list(getattr(DS, "WORD_KINDS", ()) or ()),
        "analyst_word_actions": getattr(DS, "ANALYST_WORD_ACTIONS", None),
        "payload_budget_pct": PAYLOAD_BUDGET_PCT,
        "timings": {
            "memo_build_s": {"without": without["memo_build_s"], "with": with_["memo_build_s"]},
            "surge_read_ms": with_["surge_read_ms"], "dm_surges_build_ms": notes.get("build_ms"),
            "request_median_ms": {d: {"without": without["windows"][d]["median_ms"],
                                      "with": with_["windows"][d]["median_ms"],
                                      "difference": (None if None in (
                                          without["windows"][d]["median_ms"],
                                          with_["windows"][d]["median_ms"]) else round(
                                          with_["windows"][d]["median_ms"]
                                          - without["windows"][d]["median_ms"], 1))}
                                  for d in WINDOWS},
            "request_ms": {m: {d: r["windows"][d]["request_ms"] for d in WINDOWS}
                           for m, r in (("without", without), ("with", with_))},
        },
        "bytes": {d: {"without": without["windows"][d]["bytes"],
                      "with": with_["windows"][d]["bytes"],
                      "growth_pct": None if growth[d] is None else round(growth[d], 2),
                      "stable_over_runs": (without["windows"][d]["bytes_stable"]
                                           and with_["windows"][d]["bytes_stable"])}
                  for d in WINDOWS},
        "memo_notes_bytes": len(notes_raw),
        "allow_nan_false": nan_free,
        "counts_memo": mc,
        "counts_engine": eng,
        "counts_window": {d: window_counts(with_["payloads"][d]) for d in WINDOWS},
        "board_surge_notes": (p130.get("dual_momentum_board") or {}).get("surge_notes"),
        "third_tile": third.get("symbol") if third else None,
        "attempted_writes": sorted(set(attempted)), "attempted_write_count": len(attempted),
        "attempted_data_writes": sorted(set(data_writes(attempted))),
        "baseline_data_writes_without_notes": sorted(set(data_writes(baseline_w))),
        "data_writes_beyond_baseline": new_writes(with_["attempted_writes"], baseline_w),
        "refused_connects": refused,
        "verdict": {"exit": code, "reasons": reasons},
    }
    FTP._dump(OUT / "dm_surge_probe_summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("as_of", "timings", "bytes", "allow_nan_false",
                                              "attempted_data_writes", "refused_connects",
                                              "verdict")}, default=str, indent=2,
                     ensure_ascii=False))
    return code


if __name__ == "__main__":                                   # pragma: no cover
    raise SystemExit(main())
