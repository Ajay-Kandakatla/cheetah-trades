"""📖 Book lean edge study — the staged CLI (I/O, guards). The pure half is `scripts/book_lean_edge_lib.py`.

Stages (design §3.9): cohort | pull | pull-q2 | pull-q1 | placebo | analyze | verify | render.
- cohort: Mongo READ-ONLY (find only, every pymongo write method blocked first) + the frozen 11-14 dump (sha checked)
  + 1-minute bars (the intraday cache read, else the Massive minute fetch — never `load_intraday`, which writes).
- pull / placebo / pull-q2 / pull-q1: Massive `/v3/quotes` through `orderflow.massive_pages.fetch_windowed` only.
- analyze / verify / render: no network.
Guards at start-up, in this order: the house clock refusal (09:00–16:30 ET → exit 75, also between units), the write
block, the engine check (`orderflow.depth` must be loaded from the worktree mount and expose `book_lean`).
Every stage appends per-unit JSON lines (resumable) and writes `<stage>_done.json`. The key is never printed.
🔴 OUTSIDE Gajjala · MEASURE ONLY · paper only · not advice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from chart_maps.gajjala import alerts as AL  # noqa: E402
from chart_maps.gajjala import ledger as L  # noqa: E402
from chart_maps.gajjala import store as GS  # noqa: E402
from daytrading import data as DD  # noqa: E402
from orderflow import massive_pages as MP  # noqa: E402
from orderflow import quotes as Q  # noqa: E402
from scripts import book_lean_edge_lib as B  # noqa: E402
from scripts import resiliency_study as RS  # noqa: E402

log = logging.getLogger("book_lean_edge")
STAGES = ("cohort", "pull", "pull-q2", "pull-q1", "placebo", "analyze", "verify", "render")
COMPACT_COLS = ("sip_timestamp", "bid_price", "ask_price", "bid_size", "ask_size")
AH_CELL, PM_CELL = "ah", "pm"


# ── seams (tests replace these; nothing else touches the outside world) ───────────────────────────────────────────
def _open_db():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["MONGO_DB"]]


def _stocks_key() -> str:
    from massive_keys import stocks_key
    return stocks_key() or ""


def _splits(sym: str, since_iso: str) -> list:
    from chart_maps import drop10_tab as DT
    return DT.fetch_splits_strict(sym, since_iso)


def _floats(symbols) -> dict:
    from chart_maps.gajjala import context as CTX
    return CTX.floats_for(symbols, refine=False, store=None)


def _for_massive(sym: str) -> str:
    from sepa.symbols import for_massive
    return for_massive(sym)


def _load_day(sym: str, day) -> Optional[pd.DataFrame]:
    """The intraday cache (find_one only), else the Massive minute fetch with its own breaker — never load_intraday."""
    s = _for_massive(sym)
    df = DD._mongo_get_day(s, B.as_date(day))
    if df is None or df.empty:
        df = DD._fetch_massive_minute(s, B.as_date(day), B.as_date(day), cb=DD.new_breaker())
    return B.normalise_frame(df)


# ── small I/O helpers ─────────────────────────────────────────────────────────────────────────────────────────────
def _clock(now) -> Callable[[], datetime]:
    if callable(now):
        return lambda: now().astimezone(B.ET)
    if isinstance(now, datetime):
        return lambda: now.astimezone(B.ET)
    return lambda: datetime.now(B.ET)


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return v if np.isfinite(v) else None
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, np.ndarray):
        return [_jsonable(v) for v in o.tolist()]
    return o


def _append(path: Path, row: dict, lock: Optional[threading.Lock] = None) -> None:
    line = json.dumps(_jsonable(row), sort_keys=True) + "\n"
    if lock:
        with lock:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line)
    else:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line)


def _read_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            out.append(json.loads(ln))
    return out


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(_jsonable(obj), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stride(items: list, k: Optional[int]) -> list:
    """k items at evenly spaced positions (i + 1/2) * n / k — a stride, never the first k."""
    if not k or k >= len(items):
        return list(items)
    n = len(items)
    return [items[int((i + 0.5) * n / k)] for i in range(k)]


def _rng(*keys) -> np.random.Generator:
    return np.random.default_rng([B.SEED] + [zlib.crc32(str(k).encode()) for k in keys])


def engine_guard(work_root: str) -> int:
    """orderflow.depth must come from the worktree mount and expose book_lean (the image's /app has none)."""
    from orderflow import depth as DEP
    if not str(getattr(DEP, "__file__", "")).startswith(str(work_root)) or not hasattr(DEP, "book_lean"):
        log.error("orderflow.depth is not loaded from %s or lacks book_lean — refusing (exit %d)", work_root,
                  B.EXIT_ENGINE)
        return B.EXIT_ENGINE
    return 0


# ── the quote pull (§3.4, §3.9) ───────────────────────────────────────────────────────────────────────────────────
def compact(results) -> pd.DataFrame:
    """Keeps sip_timestamp, both prices and BOTH sizes; drops NOTHING (locked, crossed, one-sided rows stay)."""
    rows = [{k: r.get(k) for k in COMPACT_COLS} for r in (results or []) if isinstance(r, dict)]
    df = pd.DataFrame.from_records(rows, columns=list(COMPACT_COLS))
    for c in COMPACT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _window_arrays(w) -> dict:
    frames = [f for f in (w.frames or []) if f is not None and len(f)]
    df = pd.concat(frames, ignore_index=True) if frames else compact([])
    ts = df["sip_timestamp"].to_numpy(dtype=float)
    ok = np.isfinite(ts)
    return {"status": w.status, "truncated": bool(w.truncated), "n_rows": int(w.n_rows), "pages": int(w.pages),
            "n_429": int(w.n_429), "n_no_ts": int((~ok).sum()), "gte": int(w.gte_ns), "lt": int(w.lt_ns),
            "ts": ts[ok].astype(np.int64), "bid": df["bid_price"].to_numpy(dtype=float)[ok],
            "ask": df["ask_price"].to_numpy(dtype=float)[ok], "bsz": df["bid_size"].to_numpy(dtype=float)[ok],
            "asz": df["ask_size"].to_numpy(dtype=float)[ok]}


def pull_unit(symbol: str, windows, *, key: str) -> dict:
    """ONE MP.fetch_windowed call over `windows`; per-window arrays + meta (never `covered`)."""
    windows = list(windows)
    pr = MP.fetch_windowed(f"{Q.BASE_URL}/v3/quotes/{_for_massive(symbol)}", key, windows=windows,
                           limit=Q.QUOTE_PAGE_LIMIT, timeout=Q.FETCH_TIMEOUT_SEC,
                           pages_per_window=Q.QUOTE_PAGES_PER_WINDOW, compact=compact, max_429=DD._CB_TRIP_AFTER,
                           workers=len(windows), label=f"bookedge {symbol}")
    ws = [_window_arrays(w) for w in pr.windows]
    return {"windows": ws, "rate_limited": pr.fault == "rate_limited",
            "pages": sum(w["pages"] for w in ws), "rows": sum(w["n_rows"] for w in ws),
            "n_429": sum(w["n_429"] for w in ws)}


def _cat(ws: list) -> tuple:
    return tuple(np.concatenate([w[k] for w in ws]) if ws else np.zeros(0) for k in ("ts", "bid", "ask", "bsz", "asz"))


def _feat(ws: list, span, *, carry_w: Optional[dict]) -> tuple:
    """(features with carry, features without) over `span` from the window list `ws` (+ the carry window)."""
    if any(w["status"] not in ("ok", "truncated") for w in ws):
        return {"failed": True}, {"failed": True}
    trunc = any(w["truncated"] for w in ws)
    arrs = _cat(ws)
    carry = None
    if carry_w is not None:
        carry = B.carry_of(carry_w["ts"], carry_w["bid"], carry_w["ask"], carry_w["bsz"], carry_w["asz"],
                           status=carry_w["status"], truncated=carry_w["truncated"])
    f = B.window_features(*arrs, span[0], span[1], truncated=trunc, carry=carry)
    nc = B.window_features(*arrs, span[0], span[1], truncated=trunc, carry=None) if carry is not None else f
    return f, nc


def q4_features(pulled: dict, sw: dict) -> dict:
    """Features of the four Q4 windows from ONE pull: AH_ALL (no carry), AH_L60 (carry: the first AH window),
    AH_L30 (carry: the window ending at its start), PM (no carry: the session starts there)."""
    ws = pulled["windows"]
    n_ah = sw["ah_n"]
    ah, pm = ws[:n_ah], ws[n_ah:]
    sp = sw["spans"]
    out: dict = {}
    out["AH_ALL"], _ = _feat(ah, sp["AH_ALL"], carry_w=None)
    out["AH_L60"], out["AH_L60__nc"] = _feat(ah[1:], sp["AH_L60"], carry_w=ah[0])
    out["AH_L30"], out["AH_L30__nc"] = _feat(ah[-1:], sp["AH_L30"], carry_w=ah[-2] if n_ah > 1 else None)
    out["PM"], _ = _feat(pm, sp["PM"], carry_w=None)
    out["_meta"] = [{k: w[k] for k in ("status", "truncated", "n_rows", "pages", "n_429", "n_no_ts")} for w in ws]
    return out


def ring_features(pulled_w: dict, ring_ns: int) -> dict:
    """Q2_k (k in Q2_PRE_MIN) cut in memory from ONE pulled window [ring − max k, ring): the longest has no carry,
    a shorter one carries the last earlier quote of the same window (when the window is ok and not truncated)."""
    out = {}
    kmax = max(B.Q2_PRE_MIN)
    for k in B.Q2_PRE_MIN:
        w0 = ring_ns - int(k * 60 * 1e9)
        if pulled_w["status"] not in ("ok", "truncated"):
            out[f"Q2_{k}"] = {"failed": True}
            continue
        carry = None
        if k < kmax:
            m = pulled_w["ts"] < w0
            carry = B.carry_of(pulled_w["ts"][m], pulled_w["bid"][m], pulled_w["ask"][m], pulled_w["bsz"][m],
                               pulled_w["asz"][m], status=pulled_w["status"], truncated=pulled_w["truncated"])
        out[f"Q2_{k}"] = B.window_features(pulled_w["ts"], pulled_w["bid"], pulled_w["ask"], pulled_w["bsz"],
                                           pulled_w["asz"], w0, ring_ns, truncated=pulled_w["truncated"], carry=carry)
    return out


def _entry_spread(symbol: str, fill_t: Optional[str], *, key: str) -> Optional[float]:
    """The measured half-spread ($, time-weighted over valid time) of the T_PMH entry minute (sens.real_spread)."""
    t = B.to_utc(fill_t)
    if t is None:
        return None
    w0 = B.ns_of(t)
    w1 = w0 + int(60 * 1e9)
    p = pull_unit(symbol, [(w0, w1)], key=key)
    w = p["windows"][0]
    if w["status"] != "ok":
        return None
    f = B.window_features(w["ts"], w["bid"], w["ask"], w["bsz"], w["asz"], w0, w1, truncated=w["truncated"])
    mid, sp = f.get("mid_last"), f.get("spread_pct_tw")
    if sp is None:
        return None
    ref = mid if mid else float(np.nanmedian((w["bid"] + w["ask"]) / 2)) if len(w["bid"]) else None
    return B._r(sp / 100 * ref / 2) if ref else None


RETRY_STATUSES = ("error", "http")


def _retryable(row: dict) -> bool:
    """Re-queued once at the end (one unit in flight): a rate-limited pull, or a window that failed in transport
    (status "error", e.g. a read timeout) or got a non-200 answer (status "http" — `MP.WindowResult` keeps no status
    code, so a 5xx cannot be told from a 4xx; every HTTP failure is re-asked once and then written as it came).
    A written row that is still retryable is NOT done: a re-run of the stage re-asks it (resume)."""
    return bool(row.get("rate_limited") or row.get("error")
                or any(m.get("status") in RETRY_STATUSES for m in row.get("meta") or []))


def _run_units(units: list, work: Callable, *, per_unit_windows: int, clock: Callable, out_path: Path) -> dict:
    """Run `work(unit) -> row` over units with ≤ FETCH_WORKERS requests in flight; rate-limited units and units with a
    transport-failed window are re-queued once at the end with one in flight, then written as they come; the refusal
    window is checked before every unit (checkpoint → exit 75)."""
    lock = threading.Lock()
    stats = {"done": 0, "rate_limited": 0, "requeued": 0, "refused": False}
    retry: list = []
    par = max(1, MP.FETCH_WORKERS // max(1, per_unit_windows))

    def one(u, final: bool):
        row = work(u)
        if _retryable(row) and not final:
            with lock:
                retry.append(u)
                stats["requeued"] += 1
            return
        if row.get("rate_limited"):
            stats["rate_limited"] += 1
        _append(out_path, row, lock)
        with lock:
            stats["done"] += 1

    for batch, final, workers in ((units, False, par), (retry, True, 1)):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = []
            for u in list(batch):
                if RS.refused_window(clock()):
                    stats["refused"] = True
                    break
                futs.append(pool.submit(one, u, final))
            for f in futs:
                f.result()
        if stats["refused"]:
            break
    return stats


# ── stage: cohort ─────────────────────────────────────────────────────────────────────────────────────────────────
def _members(units) -> dict:
    out: dict = {}
    for u in units:
        out.setdefault(u["symbol"], set()).add(u["date"])
    return out


def _placebo_session(D: str, sym: str, members: dict, span_from: str) -> Optional[str]:
    """A seeded prior session d (inside the span, within PLACEBO_LOOKBACK market days) where the name was NOT a Tier A
    member — neither on d (the after-hours windows) NOR on the next market day after d (the pre-market window is read
    on it, §3.7)."""
    cands = []
    d = B.as_date(D)
    mem = members.get(sym, set())
    for _ in range(B.PLACEBO_LOOKBACK):
        d = L._prev_market_day(d)
        if d.isoformat() < span_from:
            break
        if d.isoformat() not in mem and L._next_market_day(d).isoformat() not in mem:
            cands.append(d.isoformat())
    if not cands:
        return None
    return cands[int(_rng("placebo", D, sym).integers(0, len(cands)))]


def _placebo_plan(rows_a: list, span_from: Optional[str] = None) -> dict:
    """{(date, symbol): (placebo session, its next market day)} re-derived from the cohort rows with the CURRENT
    `_placebo_session` (members = every Tier A row, held included — the same set stage `cohort` used; span from the
    cohort's first date). Stage `placebo` and the analysis both read this, never the stored `placebo_session`."""
    members = _members(rows_a)
    span = span_from or min((r["date"] for r in rows_a), default=None)
    plan = {}
    for r in rows_a:
        ps = _placebo_session(r["date"], r["symbol"], members, span) if span else None
        plan[(r["date"], r["symbol"])] = (ps, L._next_market_day(B.as_date(ps)).isoformat() if ps else None)
    return plan


def _cohort_span(out: Path) -> Optional[str]:
    cd = out / "cohort_done.json"
    if not cd.exists():
        return None
    dates = (json.loads(cd.read_text()).get("tier_a") or {}).get("dates") or []
    return dates[0] if dates else None


def _random_minutes(ring: datetime, day, rang: str) -> list:
    """Q2_PLACEBO_DRAWS seeded minutes of the same session part, ≥ max(Q2_PRE_MIN) min from the ring, each with room
    for a full window inside the part."""
    rc, ec = AL._closes(B.as_date(day))
    parts = {L.RANGS[0]: (DD.ET_PREMARKET_OPEN, DD.ET_RTH_OPEN), L.RANGS[1]: (DD.ET_RTH_OPEN, rc),
             L.RANGS[2]: (rc, ec)}
    lo_t, hi_t = parts.get(rang, parts[L.RANGS[1]])
    kmax = timedelta(minutes=max(B.Q2_PRE_MIN))
    lo, hi = B.et_at(day, lo_t) + kmax, B.et_at(day, hi_t)
    cands = []
    t = lo
    while t <= hi:
        if abs((t - ring).total_seconds()) >= kmax.total_seconds():
            cands.append(t)
        t += timedelta(minutes=1)
    if not cands:
        return []
    pick = _rng("q2", ring.isoformat()).choice(len(cands), size=min(B.Q2_PLACEBO_DRAWS, len(cands)), replace=False)
    return [cands[int(i)].isoformat() for i in sorted(pick)]


def _q2_rows(db, freeze: str, span_from: str) -> tuple:
    rows = list(db[GS.LEDGER].find({"kind": {"$in": list(L.KINDS)}},
                                   {"date": 1, "symbol": 1, "kind": 1, "alert": 1, "same": 1}))
    counts = {"rows": len(rows), "first_per_key": 0, "no_plan_dropped": 0, "pending_dropped": 0, "out_of_span": 0}
    first: dict = {}
    for r in rows:
        d = B.iso(r.get("date"))
        if d > freeze or d < span_from:
            counts["out_of_span"] += 1
            continue
        k = (d, str(r.get("symbol") or "").upper(), r.get("kind"))
        at = B.to_utc((r.get("alert") or {}).get("at"))
        key_t = at.isoformat() if at else "~"
        if k not in first or key_t < first[k][0]:
            first[k] = (key_t, r)
    counts["first_per_key"] = len(first)
    rings = []
    for k in sorted(first):
        r = first[k][1]
        a, s = r.get("alert") or {}, r.get("same") or {}
        if a.get("plan") != L.PLANS[0]:
            counts["no_plan_dropped"] += 1
            continue
        if not s or not s.get("end_date") or B.iso(s["end_date"]) > freeze:
            counts["pending_dropped"] += 1
            continue
        rings.append({"date": k[0], "symbol": k[1], "kind": k[2], "alert": a, "same": s})
    return rings, counts


def stage_cohort(args, out: Path, clock) -> int:
    dump_path = Path(args.scan_dump)
    if _sha256(dump_path) != B.DUMP_SHA256:
        log.error("scan dump sha mismatch — refusing (exit %d)", B.EXIT_SHA)
        return B.EXIT_SHA
    dump_rows = json.loads(dump_path.read_text(encoding="utf-8"))
    db = _open_db()
    DD._MONGO.update(pid=os.getpid(), coll=db["intraday_cache"])     # the read handle: no create_index
    live_rows = list(db[GS.SCAN].find({}, {"date": 1, "symbol": 1, "held": 1, "first_qualified_at": 1,
                                           "last.source": 1}))
    promo = ({(B.iso(r.get("date")), str(r.get("symbol") or "").upper())
              for r in live_rows if ((r.get("last") or {}).get("source") == "promo")},
             {B.iso(r.get("date")) for r in live_rows})
    try:
        dump_units, dc = B.cohort_units(dump_rows)
        live_units, lc = B.cohort_units(live_rows)
        live_from = min((u["date"] for u in live_units), default=None)
        units = B.merge_units(dump_units, live_units, live_from)
    except ValueError as exc:
        log.error("cohort key: %s (exit %d)", exc, B.EXIT_SHA)
        return B.EXIT_SHA
    freeze = args.freeze
    d1_of = {d: L._next_market_day(B.as_date(d)).isoformat() for d in sorted({u["date"] for u in units})}
    units = [u for u in units if d1_of[u["date"]] <= freeze]
    all_dates = sorted({u["date"] for u in units})
    span_from = all_dates[0] if all_dates else freeze
    members = _members(units)
    counts = {"dump_rows": dc["rows"], "dump_unique": dc["unique"], "dump_dupes_collapsed": dc["dupes_collapsed"],
              "dump_pair_disagree": dc["pair_disagree"],
              "dump_used": sum(1 for u in units if live_from is None or u["date"] < live_from),
              "live_used": sum(1 for u in units if live_from is not None and u["date"] >= live_from),
              "n_units": len(units), "held_dropped": sum(1 for u in units if u["held"])}
    counts["n_after_held"] = counts["n_units"] - counts["held_dropped"]
    counts["n_dates"] = len(all_dates)
    counts["n_symbols"] = len({u["symbol"] for u in units})
    counts["dates"] = all_dates
    counts["sources"] = {"scan_dump_sha256": B.DUMP_SHA256, "live_from": live_from}
    is_d, oos_d = B.halves_of(all_dates)
    if args.limit_dates:
        keep = set(_stride(all_dates, args.limit_dates))
        units = [u for u in units if u["date"] in keep]
        counts["limit_dates"] = sorted(keep)
    tier_a_keys = {(u["date"], u["symbol"]) for u in units}
    post = list(db[GS.POST].find({}, {"date": 1, "symbol": 1}))
    post_keys = {(B.iso(r.get("date")), str(r.get("symbol") or "").upper()) for r in post}
    carry = {}
    for r in db[GS.AH_CARRY].find({}, {"date": 1, "names": 1}):
        carry[B.iso(r.get("date"))] = {str(s).upper() for s in (r.get("names") or {})}
    rings, q2c = _q2_rows(db, freeze, span_from)
    ring_kinds: dict = {}
    for rg in rings:
        ring_kinds.setdefault((rg["date"], rg["symbol"]), set()).add(rg["kind"])
    tb = [{"date": d, "symbol": s, "d1": d1_of.get(d)} for (d, s) in sorted(post_keys)
          if d in d1_of and d1_of[d] <= freeze and (d, s) not in tier_a_keys and
          (not args.limit_dates or d in set(counts.get("limit_dates", [])))]
    (out / "cohort_b.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in tb), encoding="utf-8")
    if args.limit_dates:
        keep = set(counts["limit_dates"])
        rings = [r for r in rings if r["date"] in keep or B.iso(r["same"].get("end_date")) in keep]
    q2_is, _q2_oos = B.halves_of({r["date"] for r in rings})
    is_set, q2_is_set = set(is_d), set(q2_is)
    by_sym: dict = {}
    for u in units:
        by_sym.setdefault(u["symbol"], {"units": [], "rings": []})["units"].append(u)
    for rg in rings:
        by_sym.setdefault(rg["symbol"], {"units": [], "rings": []})["rings"].append(rg)
    path_a, path_q2 = out / "cohort_a.jsonl", out / "cohort_q2.jsonl"
    done_a = {(r["date"], r["symbol"]) for r in _read_jsonl(path_a)}
    done_q2 = {(r["date"], r["symbol"], r["kind"]) for r in _read_jsonl(path_q2)}
    lock = threading.Lock()
    split_stats = {"checked": 0, "failed": 0}

    def do_symbol(sym: str):
        grp = by_sym[sym]
        cache: dict = {}

        def day(d):
            if d not in cache:
                cache[d] = _load_day(sym, d)
            return cache[d]
        splits = None
        if grp["units"]:
            try:
                splits = _splits(sym, (B.as_date(min(u["date"] for u in grp["units"])) + timedelta(days=1)).isoformat())
                with lock:
                    split_stats["checked"] += 1
            except Exception as exc:                                    # noqa: BLE001
                log.warning("split check failed for %s: %s", sym, type(exc).__name__)
                with lock:
                    split_stats["failed"] += 1
        for u in grp["units"]:
            if (u["date"], u["symbol"]) in done_a:
                continue
            _append(path_a, _unit_row(u, d1_of[u["date"]], day, splits, ring_kinds, post_keys, carry, promo,
                                      members, span_from, is_set), lock)
        for rg in grp["rings"]:
            if (rg["date"], rg["symbol"], rg["kind"]) in done_q2:
                continue
            _append(path_q2, _ring_row(rg, day, q2_is_set), lock)

    syms = sorted(by_sym)
    refused = False
    with ThreadPoolExecutor(max_workers=MP.FETCH_WORKERS) as pool:
        futs = []
        for s in syms:
            if RS.refused_window(clock()):
                refused = True
                break
            futs.append(pool.submit(do_symbol, s))
        for f in futs:
            f.result()
    if refused:
        return B.EXIT_REFUSED
    rows_a = _read_jsonl(path_a)
    q1 = _q1_sample(rows_a)
    (out / "cohort_q1.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in q1), encoding="utf-8")
    counts.update(listed_after_cut=sum(1 for r in rows_a if r["listed"].get(AH_CELL) == "listed_after_cut"),
                  no_listed_time=sum(1 for r in rows_a if r["listed"].get(AH_CELL) == "no_listed_time"),
                  listed_in_window=sum(1 for r in rows_a if r.get("listed_in_window")))
    q2c.update(rings=len(rings), aplus=sum(1 for r in rings if r["kind"] == L.KINDS[1]),
               potential=sum(1 for r in rings if r["kind"] == L.KINDS[0]),
               by_rang={g: sum(1 for r in rings if r["alert"].get("rang") == g) for g in L.RANGS},
               dates=len({r["date"] for r in rings}), aplus_alone="TOO_SMALL")
    floats = {}
    if args.floats:
        try:
            before = len(RS.ATTEMPTED)
            fr = _floats(sorted({u["symbol"] for u in units}))
            floats = {s: (v or {}).get("shares") for s, v in (fr or {}).items()}
            if len(RS.ATTEMPTED) > before:
                log.warning("float lookup attempted %d blocked writes", len(RS.ATTEMPTED) - before)
        except Exception as exc:                                        # noqa: BLE001
            log.warning("float lookup failed: %s", type(exc).__name__)
    _write_json(out / "floats.json", floats)
    done = {"tier_a": counts, "tier_b": {"frozen_units": len(tb), "frozen_dates": len({r["date"] for r in tb}),
                                         "pulled": False},
            "q2": q2c, "q1": {"n_name_days": len(q1)}, "splits": split_stats,
            "oos": {"is_dates": is_d, "oos_dates": oos_d, "q2_is_dates": q2_is}, "freeze": freeze}
    _write_json(out / "cohort_done.json", done)
    log.info("cohort: dump %d rows -> %d unique (%d collapsed); dump_used %d + live_used %d = %d units; held %d; "
             "after held %d; dates %d; rings %d (A+ %d, potentials %d); Tier B frozen %d",
             counts["dump_rows"], counts["dump_unique"], counts["dump_dupes_collapsed"], counts["dump_used"],
             counts["live_used"], counts["n_units"], counts["held_dropped"], counts["n_after_held"],
             counts["n_dates"], q2c["rings"], q2c["aplus"], q2c["potential"], len(tb))
    return 0


def _unit_row(u, d1, day, splits, ring_kinds, post_keys, carry, promo, members, span_from, is_set) -> dict:
    D, sym = u["date"], u["symbol"]
    sw = B.session_windows(D, d1)
    row = {"date": D, "symbol": sym, "d1": d1, "held": u["held"], "half": "is" if D in is_set else "oos",
           "first_qualified_at": u["first_qualified_at"], "sources": u["sources"], "drops": [],
           "tags": {"gg_scan": True, "ah_cand": (D, sym) in post_keys, "ah_carry": sym in carry.get(D, set()),
                    "potential": L.KINDS[0] in ring_kinds.get((D, sym), set()),
                    "aplus": L.KINDS[1] in ring_kinds.get((D, sym), set()),
                    "promo": ((D, sym) in promo[0]) if D in promo[1] else None},
           "placebo_session": _placebo_session(D, sym, members, span_from)}
    row["placebo_d1"] = L._next_market_day(B.as_date(row["placebo_session"])).isoformat() if row["placebo_session"] else None
    fq = B.to_utc(u["first_qualified_at"])
    listed = {}
    for cell, cut in ((AH_CELL, sw["ah_cut_utc"]), (PM_CELL, sw["pm_cut_utc"])):
        listed[cell] = (None if u["held"] else "no_listed_time" if fq is None else
                        "listed_after_cut" if fq >= cut else None)
    row["listed"] = listed
    row["listed_in_window"] = bool(fq is not None and sw["l60_utc"] <= fq < sw["ah_cut_utc"])
    if u["held"]:
        return row
    df_d, df_d1 = day(D), day(d1)
    ctl = B.bar_controls(df_d, df_d1, D, d1)
    ts = ctl.pop("_ts")
    oc = B.outcomes(df_d1, d1, ctl.get("cut_px"), ctl.get("reg_close"))
    ots = oc.pop("_outcome_ts_min")
    if ctl.get("cut_px") is not None and ots is not None:
        last_closed = B.closed_slice(df_d, sw["ah_cut_utc"])
        B.check_no_leak(feature_ts_max=ts.get("ah_feature_ts_max"), base_ts=ts.get("ah_base_ts"),
                        last_closed_ts=last_closed.index[-1].to_pydatetime().replace(tzinfo=B.UTC),
                        outcome_ts_min=ots, cut=sw["ah_cut_utc"])
    if ts.get("pm_feature_ts_max") is not None and ots is not None:
        B.check_no_leak(feature_ts_max=ts["pm_feature_ts_max"], base_ts=None, last_closed_ts=None,
                        outcome_ts_min=ots, cut=sw["pm_cut_utc"])
    if df_d1 is None or oc.get("rth_high") is None:
        row["drops"].append("no_d1_bars")
    if ctl.get("cut_px") is None:
        row["drops"].append("no_cut_px")
    if splits is not None:
        hit = [B.iso(s.get("execution_date")) for s in splits or []]
        row["split"] = any(D < h <= d1 for h in hit)
        if row["split"]:
            row["drops"].append("split")
    else:
        row["split"] = None
    row["controls"], row["outcomes"] = ctl, oc
    row["t_pmh"] = B.t_pmh(df_d1, d1) if df_d1 is not None else B._blank_trade("no_d1_bars")
    row["t_open"] = B.t_open(df_d1, d1)
    return row


def _ring_row(rg, day, q2_is_set) -> dict:
    a, s = rg["alert"], rg["same"]
    end = B.iso(s.get("end_date"))
    df = day(end)
    bars = L.bars_from_frame(df) if df is not None else []
    at = B.to_utc(a.get("at"))
    tr = B.ring_trade(rg, bars)
    row = {"date": rg["date"], "symbol": rg["symbol"], "kind": rg["kind"], "rang": a.get("rang"),
           "at": at.isoformat() if at else None, "trigger": B._f(a.get("trigger")), "end_date": end,
           "half": "is" if rg["date"] in q2_is_set else "oos", "trade": tr,
           "break_on": a.get("break_on"), "no_bars": not bool(bars)}
    row["random_minutes"] = _random_minutes(at, at.astimezone(B.ET).date(), a.get("rang")) if at else []
    return row


def _q1_sample(rows_a: list) -> list:
    """Q1_PER_BUCKET name-days per price bucket (of reg_close) per date half, round-robin over dates."""
    out = []
    pool: dict = {}
    for r in rows_a:
        if r.get("held") or not r.get("controls"):
            continue
        b = B.price_bucket((r.get("controls") or {}).get("reg_close"))
        if b is None:
            continue
        pool.setdefault((b, r["half"]), {}).setdefault(r["date"], []).append(r)
    for (b, half), by_date in sorted(pool.items()):
        rng = _rng("q1", b, half)
        queues = {d: list(rng.permutation(len(v))) for d, v in by_date.items()}
        dates = sorted(by_date)
        picked = 0
        while picked < B.Q1_PER_BUCKET and any(queues[d] for d in dates):
            for d in dates:
                if picked >= B.Q1_PER_BUCKET:
                    break
                if queues[d]:
                    r = by_date[d][int(queues[d].pop(0))]
                    out.append({"date": d, "symbol": r["symbol"], "bucket": b, "half": half})
                    picked += 1
    return out


# ── stages: pulls ─────────────────────────────────────────────────────────────────────────────────────────────────
def _units_probe(key: str) -> dict:
    sym, d, (h0, m0, s0), (h1, m1, s1), px = B.UNITS_PROBE
    w0 = B.ns_of(B.et_at(d, (h0, m0)) + timedelta(seconds=s0))
    w1 = B.ns_of(B.et_at(d, (h1, m1)) + timedelta(seconds=s1))
    try:
        w = pull_unit(sym, [(w0, w1)], key=key)["windows"][0]
    except Exception as exc:                                            # noqa: BLE001
        return {"error": type(exc).__name__}
    at_px = w["asz"][np.isclose(w["ask"], px)]
    sizes = np.concatenate([w["bsz"], w["asz"]])
    sizes = sizes[np.isfinite(sizes)]
    return {"symbol": sym, "date": d, "n_quotes": int(len(w["ts"])), "status": w["status"],
            "ask_size_at_px": {"px": px, "min": B._f(at_px.min()) if len(at_px) else None,
                               "median": B._f(np.median(at_px)) if len(at_px) else None,
                               "max": B._f(at_px.max()) if len(at_px) else None},
            "all_round_lots": bool(len(sizes) and np.all(np.mod(sizes, 100) == 0)),
            "min_size": B._f(sizes.min()) if len(sizes) else None}


def _pull_q4_rows(rows: list, out_name: str, args, out: Path, clock, *, placebo: bool = False) -> int:
    key = _stocks_key()
    path = out / out_name

    def kq(r, session):
        return (r["date"], r["symbol"], session) if placebo else (r["date"], r["symbol"])
    done = {kq(r, r.get("session")) for r in _read_jsonl(path) if not _retryable(r)}
    todo = [r for r in rows if kq(r, r.get("placebo_session")) not in done]
    order = [todo[int(i)] for i in _rng(out_name).permutation(len(todo))]
    order = _stride(order, args.limit)
    t0 = time.time()

    def work(r):
        D, d1 = (r["placebo_session"], r["placebo_d1"]) if placebo else (r["date"], r["d1"])
        sw = B.session_windows(D, d1)
        try:
            p = pull_unit(r["symbol"], sw["pulled"], key=key)
        except Exception as exc:                                        # noqa: BLE001
            return {"date": r["date"], "symbol": r["symbol"], "error": type(exc).__name__, "features": {}}
        row = {"date": r["date"], "symbol": r["symbol"], "session": D, "rate_limited": p["rate_limited"],
               "pages": p["pages"], "rows": p["rows"], "n_429": p["n_429"], "features": q4_features(p, sw)}
        row["meta"] = row["features"].pop("_meta")
        tp = r.get("t_pmh") or {}
        if not placebo and tp.get("filled"):
            try:
                row["entry_half_spread"] = _entry_spread(r["symbol"], tp.get("fill_t"), key=key)
            except Exception as exc:                                    # noqa: BLE001
                row["entry_half_spread"] = None
                row["entry_half_spread_error"] = type(exc).__name__
        return row
    st = _run_units(order, work, per_unit_windows=len(B.WINDOW_NAMES), clock=clock, out_path=path)
    st["wall_s"] = round(time.time() - t0)
    _write_json(out / f"{out_name.split('.')[0]}_done.json", st)
    log.info("%s: %d units written, %d rate-limited, refused=%s, %ds", out_name, st["done"], st["rate_limited"],
             st["refused"], st["wall_s"])
    return B.EXIT_REFUSED if st["refused"] else 0


def stage_pull(args, out: Path, clock) -> int:
    if args.tier == "B":
        rows = _read_jsonl(out / "cohort_b.jsonl")
        return _pull_q4_rows(rows, "pull_b.jsonl", args, out, clock)
    if not (out / "units.json").exists():
        _write_json(out / "units.json", _units_probe(_stocks_key()))
    rows = [r for r in _read_jsonl(out / "cohort_a.jsonl") if not r.get("held")]
    return _pull_q4_rows(rows, "pull_a.jsonl", args, out, clock)


def stage_placebo(args, out: Path, clock) -> int:
    rows_a = _read_jsonl(out / "cohort_a.jsonl")
    plan = _placebo_plan(rows_a, _cohort_span(out))
    rows, changed = [], 0
    for r in rows_a:
        ps, pd1 = plan[(r["date"], r["symbol"])]
        changed += int(ps != r.get("placebo_session"))
        if not r.get("held") and ps:
            rows.append(dict(r, placebo_session=ps, placebo_d1=pd1))
    log.info("placebo plan: %d units with a session; %d differ from the stored cohort session", len(rows), changed)
    return _pull_q4_rows(rows, "placebo.jsonl", args, out, clock, placebo=True)


def stage_pull_q2(args, out: Path, clock) -> int:
    key = _stocks_key()
    rings = _read_jsonl(out / "cohort_q2.jsonl")
    kmax = int(max(B.Q2_PRE_MIN) * 60 * 1e9)
    t0 = time.time()
    total = {"refused": False}
    for name, pick in (("pull_q2.jsonl", "ring"), ("pull_q2_random.jsonl", "random")):
        path = out / name
        done = {(r["date"], r["symbol"], r["kind"], r.get("minute")) for r in _read_jsonl(path)}
        jobs = []
        for r in rings:
            mins = [r["at"]] if pick == "ring" else list(r.get("random_minutes") or [])
            for m in mins:
                if m and (r["date"], r["symbol"], r["kind"], m) not in done:
                    jobs.append(dict(r, minute=m))
        jobs = [jobs[int(i)] for i in _rng(name).permutation(len(jobs))]
        jobs = _stride(jobs, args.limit)

        def work(j):
            ring_ns = B.ns_of(B.to_utc(j["minute"]))
            try:
                p = pull_unit(j["symbol"], [(ring_ns - kmax, ring_ns)], key=key)
            except Exception as exc:                                    # noqa: BLE001
                return {"date": j["date"], "symbol": j["symbol"], "kind": j["kind"], "minute": j["minute"],
                        "error": type(exc).__name__, "features": {}}
            w = p["windows"][0]
            return {"date": j["date"], "symbol": j["symbol"], "kind": j["kind"], "minute": j["minute"],
                    "rate_limited": p["rate_limited"], "pages": p["pages"], "rows": p["rows"],
                    "meta": [{k: w[k] for k in ("status", "truncated", "n_rows", "pages", "n_429")}],
                    "features": ring_features(w, ring_ns)}
        st = _run_units(jobs, work, per_unit_windows=1, clock=clock, out_path=path)
        total[name] = st
        if st["refused"]:
            total["refused"] = True
            break
    total["wall_s"] = round(time.time() - t0)
    _write_json(out / "pull_q2_done.json", total)
    return B.EXIT_REFUSED if total["refused"] else 0


def stage_pull_q1(args, out: Path, clock) -> int:
    key = _stocks_key()
    rows = _read_jsonl(out / "cohort_q1.jsonl")
    path = out / "pull_q1.jsonl"
    qdir = out / "q1"
    qdir.mkdir(exist_ok=True)
    done = {(r["date"], r["symbol"]) for r in _read_jsonl(path)}
    todo = _stride([r for r in rows if (r["date"], r["symbol"]) not in done], args.limit)
    t0 = time.time()

    def work(r):
        wins = [(B.ns_of(B.et_at(r["date"], a)), B.ns_of(B.et_at(r["date"], b))) for a, b in B.Q1_WINDOWS]
        try:
            p = pull_unit(r["symbol"], wins, key=key)
        except Exception as exc:                                        # noqa: BLE001
            return dict(r, error=type(exc).__name__)
        files = []
        for i, (w, (w0, w1)) in enumerate(zip(p["windows"], wins)):
            if w["status"] != "ok":
                files.append(None)
                continue
            g = B.second_grid(w["ts"], w["bid"], w["ask"], w["bsz"], w["asz"], w0, w1)
            f = qdir / f"{r['date']}_{r['symbol']}_{i}.npz"
            np.savez_compressed(f, **g)
            files.append(f.name)
        return dict(r, rate_limited=p["rate_limited"], files=files,
                    meta=[{k: w[k] for k in ("status", "truncated", "n_rows", "pages")} for w in p["windows"]])
    st = _run_units(todo, work, per_unit_windows=len(B.Q1_WINDOWS), clock=clock, out_path=path)
    st["wall_s"] = round(time.time() - t0)
    _write_json(out / "pull_q1_done.json", st)
    return B.EXIT_REFUSED if st["refused"] else 0


# ── stage: analyze ────────────────────────────────────────────────────────────────────────────────────────────────
def _flat(prefix: str, feats: dict, row: dict) -> None:
    for w, f in (feats or {}).items():
        if not isinstance(f, dict):
            continue
        for k, v in f.items():
            if not isinstance(v, (list, dict)):
                row[f"{prefix}{w}.{k}"] = v


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    """The column, or an all-NaN column when no row carried that key."""
    return df[name] if name in df.columns else pd.Series(np.nan, index=df.index)


def _true(v) -> bool:
    """A stored flag that is really True (a NaN from a missing key is not)."""
    return isinstance(v, (bool, np.bool_)) and bool(v)


def _log1p(x):
    return np.log1p(pd.to_numeric(x, errors="coerce").clip(lower=0))


def _log(x):
    v = pd.to_numeric(x, errors="coerce")
    return np.log(v.where(v > 0))


def tier_a_frame(out: Path) -> pd.DataFrame:
    rows_a = _read_jsonl(out / "cohort_a.jsonl")
    coh = {(r["date"], r["symbol"]): r for r in rows_a if not r.get("held")}
    pulls = {(r["date"], r["symbol"]): r for r in _read_jsonl(out / "pull_a.jsonl")}
    plan = _placebo_plan(rows_a, _cohort_span(out))
    plac = {(r["date"], r["symbol"]): r for r in _read_jsonl(out / "placebo.jsonl")
            if r.get("session") is not None and r.get("session") == plan.get((r["date"], r["symbol"]), (None,))[0]}
    floats = json.loads((out / "floats.json").read_text()) if (out / "floats.json").exists() else {}
    rows = []
    for k, c in coh.items():
        if k not in pulls:
            continue
        p = pulls[k]
        r = {"date": c["date"], "symbol": c["symbol"], "half": c["half"], "drops": list(c.get("drops") or []),
             "listed_ah": c["listed"].get(AH_CELL), "listed_pm": c["listed"].get(PM_CELL),
             "pulled_ok": not p.get("error") and not p.get("rate_limited"),
             "has_placebo": k in plac, "entry_half_spread": p.get("entry_half_spread"),
             "aplus_tag": bool((c.get("tags") or {}).get("aplus")), "potential_tag": bool((c.get("tags") or {}).get("potential"))}
        r.update({f"c.{kk}": v for kk, v in (c.get("controls") or {}).items()})
        r.update({f"o.{kk}": v for kk, v in (c.get("outcomes") or {}).items()})
        r.update({f"t.{kk}": v for kk, v in (c.get("t_pmh") or {}).items()})
        r.update({f"to.{kk}": v for kk, v in (c.get("t_open") or {}).items()})
        _flat("", p.get("features"), r)
        _flat("P.", (plac.get(k) or {}).get("features"), r)
        r["float"] = floats.get(c["symbol"])
        rows.append(r)
    df = pd.DataFrame(rows)
    if len(df) == 0:
        return df
    is_syms = set(df[df["half"] == "is"]["symbol"])
    df["fresh"] = ~df["symbol"].isin(is_syms)
    return df


def _trade_cols(df: pd.DataFrame, pfx: str) -> pd.DataFrame:
    filled = df[f"{pfx}filled"].fillna(False).astype(bool)
    rn = pd.to_numeric(df[f"{pfx}r_net"], errors="coerce")
    rg = pd.to_numeric(df[f"{pfx}r_gross"], errors="coerce")
    out = pd.DataFrame(index=df.index)
    out["filled"] = filled
    out["y_after"] = np.where(filled, rn, 0.0)
    out["r_net_fill"] = np.where(filled, rn, np.nan)
    out["r_gross_fill"] = np.where(filled, rg, np.nan)
    out["r_gross_unit"] = np.where(filled, rg, 0.0)
    out["stopped"] = df[f"{pfx}stopped"].fillna(False).astype(bool)
    out["thin"] = df[f"{pfx}thin"].astype("object").where(df[f"{pfx}thin"].notna(), False).astype(bool)
    out["win15"] = pd.to_numeric(df[f"{pfx}win15"].astype("object").map(
        lambda v: np.nan if v is None or (isinstance(v, float) and v != v) else float(bool(v))), errors="coerce")
    out["best_r"] = pd.to_numeric(df[f"{pfx}best_r"], errors="coerce")
    return out


Q4_SPECS = {
    "Q4-AH": {"window": "AH_L60", "feat": "lean_tw", "kind": "lean", "cut": AH_CELL},
    "Q4-PM": {"window": "PM", "feat": "lean_tw", "kind": "lean", "cut": PM_CELL},
    "Q5-AH": {"window": "AH_L60", "feat": "bid_sz_med", "kind": "size", "cut": AH_CELL},
    "Q5-PM": {"window": "PM", "feat": "bid_sz_med", "kind": "size", "cut": PM_CELL},
}


def cell_frame(A: pd.DataFrame, cid: str, *, feat: Optional[str] = None, window: Optional[str] = None,
               drops: Optional[dict] = None) -> pd.DataFrame:
    """The unit table of one Q4 / Q5 cell + the drop reasons of the units it leaves out."""
    sp = Q4_SPECS[cid]
    w, f = window or sp["window"], feat or sp["feat"]
    ah = sp["cut"] == AH_CELL
    d = pd.DataFrame({"date": A["date"], "symbol": A["symbol"], "half": A["half"], "fresh": A["fresh"]})
    d["price"] = pd.to_numeric(A["c.cut_px" if ah else "c.pm_last"], errors="coerce")
    d["bucket"] = pd.to_numeric(A["c.price_bucket" if ah else "c.pm_price_bucket"], errors="coerce")
    d["x"] = pd.to_numeric(_col(A, f"{w}.{f}"), errors="coerce")
    d["xp"] = pd.to_numeric(_col(A, f"P.{w}.{f}"), errors="coerce")
    d.loc[_col(A, f"P.{w}.truncated").map(_true).to_numpy(dtype=bool), "xp"] = np.nan   # a window missing its end
    d["y_before"] = pd.to_numeric(A["o.nd_high_vs_cut_pct" if ah else "o.nd_open_to_high_pct"], errors="coerce")
    d = d.join(_trade_cols(A, "t."))
    nopm = A["t.why"].eq("no_pm")
    d.loc[nopm, ["y_after", "r_net_fill", "r_gross_fill", "r_gross_unit"]] = np.nan
    pfx = "ah" if ah else "pm"
    d["c_ret"] = pd.to_numeric(A[f"c.{pfx}_ret_pct"], errors="coerce")
    d["c_rvol"] = _log1p(A[f"c.{pfx}_rvol"])
    d["c_dvol"] = _log1p(A[f"c.{pfx}_dollar_vol"])
    d["dvol"] = pd.to_numeric(A[f"c.{pfx}_dollar_vol"], errors="coerce")
    d["c_price"] = _log(d["price"])
    d["c_spread"] = pd.to_numeric(_col(A, f"{w}.spread_pct_tw"), errors="coerce")
    d["qpm"] = pd.to_numeric(_col(A, f"{w}.quotes_per_min"), errors="coerce")
    d["bid_bin"] = pd.to_numeric(_col(A, f"{w}.bid_bin"), errors="coerce")
    d["stv"] = pd.to_numeric(_col(A, f"{w}.share_time_valid"), errors="coerce")
    reason = pd.Series([None] * len(A), index=A.index, dtype=object)
    for i, r in A.iterrows():
        unit = list(r["drops"])
        why = None
        for cand in ("no_d1_bars", "split"):
            if cand in unit:
                why = cand
                break
        if why is None and ah and "no_cut_px" in unit:
            why = "no_cut_px"
        if why is None and not ah and not np.isfinite(d.at[i, "price"]):
            why = "no_pm"
        lst = r["listed_ah" if ah else "listed_pm"]
        if why is None and lst:
            why = lst
        if why is None and (not r["pulled_ok"] or r.get(f"{w}.failed") is True):
            why = "pull_failed"
        if why is None and _true(r.get(f"{w}.truncated")):
            why = "truncated"
        if why is None and not (d.at[i, "stv"] > 0):
            why = "no_valid_quote"
        reason[i] = why
    d["drop"] = reason
    if drops is not None:
        drops[cid] = reason
    return d


def _ring_frame(out: Path) -> pd.DataFrame:
    coh = {(r["date"], r["symbol"], r["kind"]): r for r in _read_jsonl(out / "cohort_q2.jsonl")}
    pulls = {(r["date"], r["symbol"], r["kind"]): r for r in _read_jsonl(out / "pull_q2.jsonl")}
    rnd: dict = {}
    for r in _read_jsonl(out / "pull_q2_random.jsonl"):
        rnd.setdefault((r["date"], r["symbol"], r["kind"]), []).append(r)
    rows = []
    for k, c in coh.items():
        if k not in pulls:
            continue
        p = pulls[k]
        r = {"date": c["date"], "symbol": c["symbol"], "kind": c["kind"], "rang": c["rang"], "half": c["half"],
             "break_on": c.get("break_on"), "price": c.get("trigger"), "bucket": B.price_bucket(c.get("trigger")),
             "pulled_ok": not p.get("error") and not p.get("rate_limited")}
        r.update({f"t.{kk}": v for kk, v in (c.get("trade") or {}).items()})
        _flat("", p.get("features"), r)
        for kq in B.Q2_PRE_MIN:
            for f in ("lean_tw", "bid_sz_med", "bid_notional_med"):
                vals = [((x.get("features") or {}).get(f"Q2_{kq}") or {}).get(f) for x in rnd.get(k, [])]
                vals = [v for v in vals if v is not None]
                r[f"P.Q2_{kq}.{f}"] = float(np.mean(vals)) if vals else None
        rows.append(r)
    df = pd.DataFrame(rows)
    if len(df):
        is_syms = set(df[df["half"] == "is"]["symbol"])
        df["fresh"] = ~df["symbol"].isin(is_syms)
    return df


def q2_cell_frame(R: pd.DataFrame, feat: str, k: int = None) -> pd.DataFrame:
    kk = k if k is not None else sorted(B.Q2_PRE_MIN)[len(B.Q2_PRE_MIN) // 2]
    d = R[["date", "symbol", "kind", "rang", "half", "fresh", "price", "bucket"]].copy()
    d["x"] = pd.to_numeric(_col(R, f"Q2_{kk}.{feat}"), errors="coerce")
    d["xp"] = pd.to_numeric(_col(R, f"P.Q2_{kk}.{feat}"), errors="coerce")
    t = _trade_cols(R, "t.")
    d = d.join(t)
    d["y_before"] = t["win15"]
    d["c_price"] = _log(d["price"])
    d["c_spread"] = pd.to_numeric(_col(R, f"Q2_{kk}.spread_pct_tw"), errors="coerce")
    d["bid_bin"] = pd.to_numeric(_col(R, f"Q2_{kk}.bid_bin"), errors="coerce")
    d["stv"] = pd.to_numeric(_col(R, f"Q2_{kk}.share_time_valid"), errors="coerce")
    trunc = _col(R, f"Q2_{kk}.truncated").map(_true).to_numpy(dtype=bool)
    d["drop"] = np.where(~R["pulled_ok"], "pull_failed", np.where(trunc, "truncated",
                         np.where(~(d["stv"] > 0), "no_valid_quote", None)))
    return d


def _kept(d: pd.DataFrame) -> pd.DataFrame:
    return d[d["drop"].isna() & d["bucket"].notna()].reset_index(drop=True).assign(
        bucket=lambda z: z["bucket"].astype(int))


def _sens(df_kept: pd.DataFrame, A: pd.DataFrame, cid: str, spec_kind: str, *, date_cats, draws, seed) -> dict:
    out = {}
    lt = dict(date_cats=date_cats, draws=draws, seed=seed)
    grp = df_kept["date"].astype(str) + "|" + df_kept["bucket"].astype(str)

    def drop_tercile(col, which):
        bins = np.zeros(len(df_kept), dtype=int)
        v = df_kept[col].to_numpy(dtype=float)
        for _g, idx in df_kept.groupby(grp).indices.items():
            bins[idx] = RS.quantile_bins(np.nan_to_num(v[idx], nan=-np.inf if which == 0 else np.inf), B.TERCILES)
        return df_kept[bins != which]
    out["no_wide"] = B.light(drop_tercile("c_spread", B.TERCILES - 1), "x", "y_before", spec_kind, **lt)
    out["no_thin_quotes"] = B.light(drop_tercile("qpm", 0), "x", "y_before", spec_kind, **lt)
    if "half_spread" in df_kept.columns:
        hs = df_kept["half_spread"].to_numpy(dtype=float)
        fill = df_kept["fill_px"].to_numpy(dtype=float)
        ex = df_kept["exit_px"].to_numpy(dtype=float)
        risk = df_kept["risk"].to_numpy(dtype=float)
        with np.errstate(all="ignore"):
            rs = np.where(df_kept["filled"], ((ex - fill) - 2 * hs) / risk, 0.0)
        out["real_spread"] = B.light(df_kept.assign(y_rs=rs), "x", "y_rs", spec_kind, **lt)
    else:
        out["real_spread"] = None
    for key in ("rth_ext_high", "no_carry", "quote_base", "vs_close_described"):
        out[key] = None
    if cid.endswith("AH"):
        sp = Q4_SPECS[cid]
        nc = pd.to_numeric(df_kept["x_nc"], errors="coerce") if "x_nc" in df_kept else None
        if nc is not None:
            out["no_carry"] = B.light(df_kept.assign(x=nc), "x", "y_before", spec_kind, **lt)
        out["rth_ext_high"] = B.light(df_kept, "x", "y_ext", spec_kind, **lt)
        out["vs_close_described"] = B.light(df_kept, "x", "y_close", spec_kind, **lt)
        out["quote_base"] = B.light(df_kept, "x", "y_quote", spec_kind, **lt)
        del sp
    return out


def _drop_table(cells: dict, frames: dict) -> dict:
    """counts per reason (union), per cell, and by GLOBAL feature tercile of every primary [C13]."""
    by_cell, by_t, unread = {}, {}, {}
    for cid, d in frames.items():
        x = d["x"].to_numpy(dtype=float)
        fin = np.isfinite(x)
        bins = np.full(len(d), -1)
        if fin.any():
            bins[fin] = RS.quantile_bins(x[fin], B.TERCILES)
        by_cell[cid], by_t[cid], unread[cid] = {}, {}, {}
        for reason in B.DROP_REASONS:
            m = (d["drop"] == reason).to_numpy()
            if not m.any():
                continue
            by_cell[cid][reason] = int(m.sum())
            by_t[cid][reason] = [int((m & (bins == k)).sum()) for k in range(B.TERCILES)]
            unread[cid][reason] = int((m & (bins < 0)).sum())
    union: dict = {}
    for cid, rs in by_cell.items():
        for reason, n in rs.items():
            union[reason] = max(union.get(reason, 0), n)
    return {"counts": union, "counts_by_cell": by_cell, "by_feature_tercile": by_t,
            "by_feature_tercile_unread": unread}


def _blanks(A: pd.DataFrame) -> dict:
    out = {}
    for w in B.WINDOW_NAMES:
        if f"{w}.n_quotes" not in A.columns:
            continue
        def s(k):
            return int(pd.to_numeric(_col(A, f"{w}.{k}"), errors="coerce").fillna(0).sum())
        def m(k):
            v = pd.to_numeric(_col(A, f"{w}.{k}"), errors="coerce")
            return B._r(v.mean()) if v.notna().any() else None
        out[w] = {"n_quotes": s("n_quotes"), "one_side": s("n_one_side"), "no_size": s("n_no_size"),
                  "crossed": s("n_crossed"), "locked": s("n_locked"), "share_time_valid": m("share_time_valid"),
                  "share_time_unknown": m("share_time_unknown"), "share_time_carried": m("share_time_carried"),
                  "share_time_wide": m("share_time_wide")}
    return out


def _q1(out: Path, *, draws: int, seed: int) -> dict:
    rows = [r for r in _read_jsonl(out / "pull_q1.jsonl") if r.get("files")]
    if not rows:
        return {"dropped": "no Q1 pull"}
    recs = []
    for r in rows:
        for fn in r["files"]:
            if not fn:
                continue
            z = np.load(out / "q1" / fn)
            recs.append((r, {k: z[k] for k in z.files}))
    is_lean: dict = {}
    for r, g in recs:
        if r["half"] == "is":
            is_lean.setdefault(r["bucket"], []).append(g["lean"][np.isfinite(g["lean"])])
    edges = {b: [float(np.quantile(np.concatenate(v), j / B.TERCILES)) for j in range(1, B.TERCILES)]
             for b, v in is_lean.items() if sum(len(x) for x in v)}
    dates = sorted({r["date"] for r, _g in recs})
    syms = sorted({r["symbol"] for r, _g in recs})
    cells = {}
    best_p = None
    for b in range(B.N_BUCKETS):
        cells[str(b)] = {}
        for h in B.Q1_HORIZONS_S:
            per = []
            for r, g in recs:
                if r["bucket"] != b or b not in edges:
                    continue
                lab = B.label_terciles(g["lean"], np.full(len(g["lean"]), b), {b: edges[b]})
                tk = np.where(lab == 1, g[f"long_{h}"], np.where(lab == 0, g[f"short_{h}"], np.nan))
                mv = np.where(lab == 1, g[f"move_{h}"], np.where(lab == 0, -g[f"move_{h}"], np.nan))
                ok = np.isfinite(tk)
                fm = np.isfinite(mv)
                per.append({"r": r, "tk": float(np.nansum(tk[ok])), "n": int(ok.sum()), "mv": float(np.sum(mv[fm])),
                            "mvn": int(fm.sum()), "pos": int((mv[fm] > 0).sum())})
            if not per or sum(p["n"] for p in per) == 0:
                cells[str(b)][str(h)] = {"taker_bps": None, "dates": 0}
                continue
            dc, _ = B._codes([p["r"]["date"] for p in per], dates)
            sc, _ = B._codes([p["r"]["symbol"] for p in per], syms)
            s, n = np.array([p["tk"] for p in per]), np.array([p["n"] for p in per], dtype=float)
            mean, p_d = B.one_sided_p(np.bincount(dc, s, len(dates)), np.bincount(dc, n, len(dates)), draws, seed)
            _m, p_s = B.one_sided_p(np.bincount(sc, s, len(syms)), np.bincount(sc, n, len(syms)), draws, seed)
            p_used = max(p_d, p_s) if p_d is not None and p_s is not None else None
            n_dates = int(len({p["r"]["date"] for p in per if p["n"] > 0}))
            halves = {}
            for hv in ("is", "oos"):
                hp = [p for p in per if p["r"]["half"] == hv]
                hn = sum(p["n"] for p in hp)
                halves[hv] = B._r(sum(p["tk"] for p in hp) / hn) if hn else None
            mvn = sum(p["mvn"] for p in per)
            surv = bool(p_used is not None and p_used <= B.ALPHA / B.Q1_FAMILY_N)
            cells[str(b)][str(h)] = {"taker_bps": B._r(mean), "p_date": B._r(p_d, B.DEP.BOOK_LEAN_MICRO_DP),
                                     "p_symbol": B._r(p_s, B.DEP.BOOK_LEAN_MICRO_DP),
                                     "p_used": B._r(p_used, B.DEP.BOOK_LEAN_MICRO_DP), "survives_family": surv,
                                     "dates": n_dates, "is_mean": halves["is"], "oos_mean": halves["oos"],
                                     "move_halfspreads": B._r(sum(p["mv"] for p in per) / mvn) if mvn else None,
                                     "sign_hit_rate": B._r(sum(p["pos"] for p in per) / mvn) if mvn else None,
                                     "seconds": int(n.sum())}
            ok_edge = (surv and n_dates >= B.MIN_N and (halves["is"] or 0) > 0 and (halves["oos"] or 0) > 0)
            best_p = "EDGE" if ok_edge else best_p
    any_floor = any((c.get("dates") or 0) >= B.MIN_N for hh in cells.values() for c in hh.values())
    verdict = best_p or ("NULL" if any_floor else "TOO_SMALL")
    return {"cells": cells, "edges": {str(k): [B._r(e) for e in v] for k, v in edges.items()}, "verdict": verdict,
            "family_n": B.Q1_FAMILY_N, "bar": B._r(B.ALPHA / B.Q1_FAMILY_N, B.DEP.BOOK_LEAN_MICRO_DP)}


def analyze(out: Path, *, draws: int, seed: int) -> dict:
    """Every cell, gate and word from the stored features (no network). Smoke = draws that cannot resolve the family."""
    smoke = 1 / (draws + 1) > B.ALPHA / B.FAMILY_N
    sdraws = draws
    A = tier_a_frame(out)
    R = _ring_frame(out)
    cdone = json.loads((out / "cohort_done.json").read_text()) if (out / "cohort_done.json").exists() else {}
    date_cats = sorted(set(A["date"])) if len(A) else []
    q2_dates = sorted(set(R["date"])) if len(R) else []
    kw = dict(draws=draws, shuffle_draws=sdraws, seed=seed)
    drops: dict = {}
    frames: dict = {}
    primary: dict = {}
    sens: dict = {}
    for cid, sp in Q4_SPECS.items():
        if not len(A):
            break
        d = cell_frame(A, cid, drops=drops)
        frames[cid] = d
        kept = _kept(d)
        if cid.endswith("AH"):
            idx = d["drop"].isna() & d["bucket"].notna()
            src = A[idx.to_numpy()].reset_index(drop=True)
            kept["x_nc"] = pd.to_numeric(_col(src, f"{sp['window']}__nc.{sp['feat']}"), errors="coerce")
            kept["y_ext"] = pd.to_numeric(src["o.nd_ext_high_vs_cut_pct"], errors="coerce")
            kept["y_close"] = pd.to_numeric(src["o.nd_high_vs_close_pct"], errors="coerce")
            mid = pd.to_numeric(_col(src, "AH_L30.mid_last"), errors="coerce")
            kept["y_quote"] = (pd.to_numeric(src["o.rth_high"], errors="coerce") / mid - 1) * 100
        idx = d["drop"].isna() & d["bucket"].notna()
        src = A[idx.to_numpy()].reset_index(drop=True)
        kept["half_spread"] = pd.to_numeric(src["entry_half_spread"], errors="coerce")
        for c in ("fill_px", "exit_px", "risk"):
            kept[c] = pd.to_numeric(src[f"t.{c}"], errors="coerce")
        spec = {"id": cid, "feature": f"{sp['window']}.{sp['feat']}", "kind": sp["kind"], "r_cell": True,
                "strata": ["date", "price_bucket"] + (["price_half"] * (sp["kind"] == "size")),
                "controls": ("c_ret", "c_rvol", "c_dvol", "c_price", "c_spread"),
                "twin_covs": ("c_ret", "c_rvol", "c_dvol", "c_price")}
        cell = B.build_cell(kept, spec, date_cats=date_cats, **kw)
        cell["sens"] = _sens(kept, A, cid, sp["kind"], date_cats=date_cats, draws=draws, seed=seed)
        cell.pop("_sides", None)
        primary[cid] = cell
        frames[cid] = d
        sens[cid] = kept
    for cid, feat in (("Q2-L", "lean_tw"), ("Q2-S", "bid_sz_med")):
        if not len(R):
            break
        d = q2_cell_frame(R, feat)
        frames[cid] = d
        kept = _kept(d)
        spec = {"id": cid, "feature": f"Q2_5.{feat}", "kind": "q2_lean" if feat == "lean_tw" else "q2_size",
                "r_cell": True, "strata": ["date", "kind", "rang", "price_bucket"] + (["price_half"] * (feat != "lean_tw")),
                "controls": ("c_price", "c_spread"), "twin_covs": ("c_price",)}
        cell = B.build_cell(kept, spec, date_cats=q2_dates, **kw)
        cell["sens"] = {}
        cell.pop("_sides", None)
        primary[cid] = cell
    if smoke:
        for c in primary.values():
            c["word"] = B.SMOKE_WORD
    lt = dict(draws=draws, seed=seed)
    q4_sec, q5_sec, q2_sec = {}, {}, {}
    if len(A):
        for w, f in (("AH_ALL", "lean_tw"), ("AH_L30", "lean_tw"), ("AH_L60", "lean_last"), ("PM", "lean_last"),
                     ("AH_L60", "spread_pct_tw")):
            cid = "Q4-PM" if w == "PM" else "Q4-AH"
            k = _kept(cell_frame(A, cid, feat=f, window=w))
            q4_sec[f"{w}.{f}"] = B.light(k, "x", "y_before", "lean", date_cats=date_cats, **lt)
        k = _kept(frames["Q4-AH"]) if "Q4-AH" in frames else None
        if k is not None:
            src = A[(frames["Q4-AH"]["drop"].isna() & frames["Q4-AH"]["bucket"].notna()).to_numpy()].reset_index(drop=True)
            for o in ("ran_aplus", "ran_scan", "ran_his40", "ran_task20"):
                k[o] = pd.to_numeric(src[f"o.{o}"].astype("object").map(
                    lambda v: np.nan if v is None else float(bool(v))), errors="coerce")
                q4_sec[f"AH_L60.lean_tw→{o}"] = B.light(k, "x", o, "lean", date_cats=date_cats, **lt)
            for b in range(B.N_BUCKETS):
                q4_sec[f"Q4-AH.bucket{b}"] = B.light(k[k["bucket"] == b], "x", "y_before", "lean",
                                                     date_cats=date_cats, **lt)
        for w in ("AH_L60", "PM"):
            cid = "Q5-PM" if w == "PM" else "Q5-AH"
            for f in ("net_sz_med", "bid_notional_med"):
                kk = _kept(cell_frame(A, cid, feat=f, window=w))
                q5_sec[f"{w}.{f}"] = B.light(kk, "x", "y_before", "size", date_cats=date_cats, **lt)
    if len(R):
        for kq in B.Q2_PRE_MIN:
            for f, kind in (("lean_tw", "q2_lean"), ("bid_sz_med", "q2_size"), ("bid_notional_med", "q2_size")):
                q2_sec[f"Q2_{kq}.{f}"] = B.light(_kept(q2_cell_frame(R, f, kq)), "x", "y_before", kind,
                                                 date_cats=q2_dates, **lt)
        kp = _kept(q2_cell_frame(R, "lean_tw"))
        q2_sec["potential_alone.Q2_5.lean_tw"] = B.light(kp[kp["kind"] == L.KINDS[0]], "x", "y_before", "q2_lean",
                                                         date_cats=q2_dates, **lt)
    q5 = {"primary": {k: primary[k] for k in ("Q5-AH", "Q5-PM") if k in primary}, "notional": q5_sec,
          "first_line": "best bid at ONE venue — not the stack you see across levels"}
    curves, bounds, trends = {}, {}, {}
    for cid in ("Q5-AH", "Q5-PM"):
        if cid not in sens:
            continue
        kept = sens[cid]
        src = A[(frames[cid]["drop"].isna() & frames[cid]["bucket"].notna()).to_numpy()].reset_index(drop=True)
        w = Q4_SPECS[cid]["window"]
        kept["net"] = pd.to_numeric(_col(src, f"{w}.net_sz_med"), errors="coerce")
        kept["notional"] = pd.to_numeric(_col(src, f"{w}.bid_notional_med"), errors="coerce")
        kept["per_min_vol"] = kept["x"] / pd.to_numeric(src["c.rth_min_vol_mean"], errors="coerce")
        kept["pct_float"] = kept["x"] / pd.to_numeric(src["float"], errors="coerce") * 100
        isk = (kept["half"] == "is").to_numpy()
        cv = {}
        for basis in ("x", "net"):
            bins = np.asarray([np.nan if b is None else b for b in kept[basis].map(B.size_bin)], dtype=float)
            cv[basis if basis != "x" else "bid_sz_med"] = B.curve(kept, basis, "y_before", bins=bins,
                                                                   date_cats=date_cats, **lt)
        for basis in ("notional", "per_min_vol", "pct_float"):
            e = B.quantile_edges(kept[basis], kept["bucket"], isk, B.QUINTILES)
            cv[basis] = B.curve(kept, basis, "y_before", bins=B.bin_by_edges(kept[basis], kept["bucket"], e),
                                date_cats=date_cats, **lt)
            cv[basis]["described_only"] = basis == "pct_float"
        curves[w] = cv
        bounds[w] = B.boundary_test(kept, "y_before", date_cats=date_cats, **lt)
        trends[w] = B.spearman_trend(kept, "x", "y_before", date_cats=date_cats, **lt)
    q5.update(curve=curves, boundary_at_his_number=bounds, trend=trends,
              proxy={w: b.get("proxy") for w, b in bounds.items()})
    if len(R):
        ks = _kept(q2_cell_frame(R, "bid_sz_med"))
        q5["rth_before_rings"] = B.light(ks[ks["rang"] == L.RANGS[1]], "x", "y_before", "q2_size",
                                         date_cats=q2_dates, **lt)
    t_open = {}
    if len(A):
        v = pd.to_numeric(A["to.net_pct"], errors="coerce")
        g = pd.to_numeric(A["to.gross_pct"], errors="coerce")
        t_open = {"net_mean": B._r(v.mean()), "net_median": B._r(v.median()), "gross_mean": B._r(g.mean()),
                  "gross_median": B._r(g.median()), "n": int(v.notna().sum()), "described_only": True}
    q4 = {"primary": {k: primary[k] for k in ("Q4-AH", "Q4-PM") if k in primary}, "secondary": q4_sec,
          "t_open": t_open}
    q2 = {"primary": {k: primary[k] for k in ("Q2-L", "Q2-S") if k in primary}, "secondary": q2_sec,
          "by_kind": {"potential": q2_sec.get("potential_alone.Q2_5.lean_tw"),
                      "aplus": {"word": "TOO_SMALL", "why": "by count, declared in the prereg"}}}
    if len(R):
        kp = _kept(q2_cell_frame(R, "lean_tw"))
        kpr = kp.assign(xr=kp["xp"])
        q2["ring_vs_random"] = {"ring_lean_mean": B._r(kp["x"].mean()), "random_lean_mean": B._r(kpr["xr"].mean()),
                                "diff_mean": B._r((kp["x"] - kp["xp"]).mean()),
                                "n_pairs": int((kp["x"].notna() & kp["xp"].notna()).sum())}
    q1 = _q1(out, draws=draws, seed=seed)
    verdicts = {}
    for q, ids, blk in (("Q4", ("Q4-AH", "Q4-PM"), q4), ("Q5", ("Q5-AH", "Q5-PM"), q5), ("Q2", ("Q2-L", "Q2-S"), q2)):
        ws = {i: primary[i]["word"] for i in ids if i in primary}
        verdicts[q] = {"word": B.weaker(ws.values()) if ws else "TOO_SMALL", "cells": ws}
        blk["verdict"] = verdicts[q]["word"]
    verdicts["Q1"] = {"word": B.SMOKE_WORD if smoke else q1.get("verdict", "TOO_SMALL"), "cells": {}}
    if smoke:
        q1["verdict"] = B.SMOKE_WORD
    pull_rows = _read_jsonl(out / "pull_a.jsonl")
    metas = [m for r in pull_rows for m in (r.get("meta") or [])]
    plac_used = int(A["has_placebo"].sum()) if len(A) and "has_placebo" in A else 0
    plac_rows = _read_jsonl(out / "placebo.jsonl")
    pull = {"units_done": len(pull_rows), "windows": len(metas),
            "page_turns": int(sum(r.get("pages") or 0 for r in pull_rows)),
            "rows": int(sum(r.get("rows") or 0 for r in pull_rows)),
            "truncated_windows": sum(1 for m in metas if m.get("truncated")),
            "failed_windows": sum(1 for m in metas if m.get("status") not in ("ok", "truncated")),
            "n_429": int(sum(r.get("n_429") or 0 for r in pull_rows)),
            "rate_limited_units": sum(1 for r in pull_rows if r.get("rate_limited")),
            "carried_in_units": int(pd.to_numeric(_col(A, "AH_L60.carried_in"), errors="coerce").fillna(0).sum()) if len(A) else 0,
            "sampled": {"placebo": plac_used, "placebo_rows_superseded": len(plac_rows) - plac_used,
                        "q2": len(_read_jsonl(out / "pull_q2.jsonl")),
                        "q2_random": len(_read_jsonl(out / "pull_q2_random.jsonl")),
                        "q1": len(_read_jsonl(out / "pull_q1.jsonl"))}}
    units = json.loads((out / "units.json").read_text()) if (out / "units.json").exists() else {}
    art = B.measured(
        study=B.STUDY, script=B.SCRIPT, lib=B.LIB, artifact=B.ARTIFACT, doc=B.DOC, prereg=B.PREREG,
        smoke=smoke, seed=seed, draws=draws, shuffle_draws=sdraws, alpha=B.ALPHA, family_n=B.FAMILY_N,
        definitions={"lean": "bid_size / (bid_size + ask_size) of the NBBO (orderflow.depth.book_lean), "
                             "time-weighted over valid time", "size": "best-bid shares, time-weighted median",
                     "outcome_ah": "D1 RTH high vs cut_px (the last closed price at the after-hours cut)",
                     "outcome_pm": "D1 open to RTH high", "t_pmh": "body close above the full pre-market high "
                     "(context.pm_levels_for), stop = prior 5-min low (GG E3), ledger.grade same session",
                     "win15": "runseat.from_trigger: +WC.RUNNERS_SEAT_APLUS_PCT from the trigger"},
        units={"massive_size_unit": "shares", "round_lot_floor": 100, "evidence": units},
        probes={"noii": {"socket_probed": False, "why": "WebSocket only, no history, separate plan"},
                "depth": {"history": False}, "overnight": {"nights": None, "word": "TOO_SMALL"}},
        untestable=list(B.UNTESTABLE),
        cohort={"q4": {"tier_a": cdone.get("tier_a"), "tier_b": cdone.get("tier_b")}, "q2": cdone.get("q2"),
                "q1": cdone.get("q1")},
        pull=pull, blanks=_blanks(A) if len(A) else {},
        oos={"rule": "date_halves; sign + within-stratum permutation p; house cluster floor on the full sample only",
             "is_dates": (cdone.get("oos") or {}).get("is_dates"), "oos_dates": (cdone.get("oos") or {}).get("oos_dates"),
             "edges": {cid: c.get("edges") for cid, c in primary.items()}},
        q4=q4, q5=q5, q2=q2, q1=q1, verdicts=verdicts,
        analyst_choices=ANALYST_CHOICES, his_calls=HIS_CALLS,
        limits=LIMITS, dropped=_drop_table(primary, frames) if frames else {}, not_advice=B.NOT_ADVICE)
    if smoke:
        for v in art["verdicts"].values():
            v["word"] = B.SMOKE_WORD
            v["cells"] = {k: B.SMOKE_WORD for k in v["cells"]}
        for blk in (art["q4"], art["q5"], art["q2"]):
            blk["verdict"] = B.SMOKE_WORD
    return _jsonable(art)


ANALYST_CHOICES = [
    "A1 RVOL = extended-session volume / the same day's RTH volume",
    "A2 floors = RS.verdict on contributing date clusters (full sample) + MIN_BUCKET_N contributing units and fills per arm; the wider of date / symbol CIs decides",
    "A3 Tier A extended to 10-13 with the 11-14 dump, de-duplicated by (date, symbol); live from its first stored date",
    "A4 T_PMH risk = prior 5-min low (GG E3); trigger = the house pre-market high; no fill = 0 R per unit",
    "A5 wide quotes not blanked; the widest spread tercile removed as a sensitivity",
    "A6 the adjoining window's last quote carried in (ok, not truncated); sens.no_carry beside",
    "A7 lean = time-weighted mean over valid time; sizes = time-weighted medians over valid time (executor's reading)",
    "A8 float = today's value, described only",
    "A9 next-day high = RTH highs; 04:00-20:00 high = sens.rth_ext_high",
    "A10 primary windows AH_L60, PM, 5 min before a ring",
    "A11 strata = date x price bucket (size: x price halves ranked among labelled units); controls through the gate",
    "A12 SEED, POWER, Q2_PLACEBO_DRAWS, PLACEBO_LOOKBACK, Q1_WINDOWS, Q1_PER_BUCKET, Q5_PRICE_RANKS; draws = RS.DRAWS_DEFAULT",
    "A13 overnight dropped; D = 2026-12-08 not read; Tier B frozen, not pulled",
    "A14 the house 09:00-16:30 ET refusal",
    "A15 one ring per (date, symbol, kind), first by alert.at",
    "A16 a word's 'ran next day' is measured from the last price at the after-hours cut",
    "A17 a half is read by sign + permutation p; the cluster floor on the full sample only",
    "A18 the eight-word ladder; an after-costs word needs the gross contrast on the same side",
    "A19 Q2 controls = log trigger price + spread (no return / RVOL / $ volume exists before a ring); twins on log price",
    "A20 the Q2 wrong-session feature = the mean over the ring's random minutes with a reading",
]
HIS_CALLS = ["1 what 'orders in 1000's' meant (best bid vs the stack)", "2 order of work vs the volbase study",
             "3 Tier B quote pull", "4 record the IBKR book for a forward test", "5 Imbalances feed",
             "6 which bar means 'runs next day' and from where", "7 the T_PMH R unit",
             "8 anything following a word above NULL", "9 keeping gajjala_scan / _post history past the TTL",
             "10 the 11-17 after-hours OOS read first", "11 an overnight study at >= 30 nights",
             "12 real measured spread as the verdict cost", "13 the Book lean strip's UNMEASURED tag"]
LIMITS = ["NBBO size is ONE venue's best, round lots only; no odd lots, hidden or off-exchange size",
          "watch_seat not tagged: gajjala_watch_state 'rest:' docs carry pass counters, no per-name seat list",
          "High-SI membership is not stored per date: not a tag",
          "float is today's value (not point-in-time): described only"]


# ── stages: analyze / verify / render ─────────────────────────────────────────────────────────────────────────────
def stage_analyze(args, out: Path, clock) -> int:
    smoke = 1 / (args.draws + 1) > B.ALPHA / B.FAMILY_N
    sha = None
    pre = Path(args.prereg) if args.prereg else None
    if pre is not None and pre.exists():
        sha = _sha256(pre)
    if not smoke or args.prereg_sha:
        if not args.prereg_sha or sha != args.prereg_sha:
            log.error("prereg sha mismatch or prereg missing — refusing (exit %d)", B.EXIT_SHA)
            return B.EXIT_SHA
    if not smoke:
        B.check_resolution()
    art = analyze(out, draws=args.draws, seed=args.seed)
    import os
    art.update(prereg_sha256=sha, as_of_et=clock().isoformat(), image_id=os.environ.get("STUDY_IMAGE_ID"),
               worktree_head=os.environ.get("STUDY_WORKTREE_HEAD"))
    _write_json(out / "measured.json", art)
    log.info("analyze: smoke=%s draws=%d verdicts=%s", art["smoke"], args.draws,
             {q: v["word"] for q, v in art["verdicts"].items()})
    return 0


VOLATILE = ("as_of_et", "image_id", "worktree_head", "prereg_sha256")


# ── verify, part 2: an independent re-read (raw JSONL → plain numpy; never tier_a_frame / cell_frame / build_cell) ──
def _num(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return f


def _plain_contrast(dates, strata, lab, y) -> dict:
    """top-minus-bottom inside each (date, stratum) block holding both arms, weighted by the top count (the
    RS.cell_contrast rule, written out with dicts)."""
    blocks: dict = {}
    for d, s_, l_, v in zip(dates, strata, lab, y):
        b = blocks.setdefault((d, s_), {1: [], 0: []})
        b[int(l_)].append(v)
    num = w = 0.0
    top = bot = 0
    dates_c = set()
    for (d, _s), b in blocks.items():
        if b[1] and b[0]:
            n1 = len(b[1])
            num += n1 * (sum(b[1]) / n1 - sum(b[0]) / len(b[0]))
            w += n1
            top += n1
            bot += len(b[0])
            dates_c.add(d)
    return {"effect": (num / w) if w > 0 else None, "contrib_top": top, "contrib_bottom": bot,
            "dates_contrib": len(dates_c), "labelled_top": int(sum(1 for l_ in lab if l_ == 1)),
            "labelled_bottom": int(sum(1 for l_ in lab if l_ == 0))}


def _plain_cell(units: list) -> dict:
    """units: dicts with date, bucket, half, stratum, x, y_before, y_after. Edges cut on IS per bucket, frozen."""
    edges = {}
    for b in sorted({u["bucket"] for u in units}):
        v = [u["x"] for u in units if u["bucket"] == b and u["half"] == "is" and np.isfinite(u["x"])]
        if v:
            edges[b] = [float(np.quantile(v, j / B.TERCILES)) for j in range(1, B.TERCILES)]
    out = {"units": len(units), "edges": {str(k): v for k, v in edges.items()}}
    for side, yk in (("before", "y_before"), ("after", "y_after")):
        rows = []
        for u in units:
            e = edges.get(u["bucket"])
            if e is None or not np.isfinite(u["x"]) or not np.isfinite(u[yk]):
                continue
            k = int(np.searchsorted(np.asarray(e), u["x"], side="left"))
            if k in (0, B.TERCILES - 1):
                rows.append((u["date"], u["stratum"], 1 if k == B.TERCILES - 1 else 0, u[yk]))
        out[side] = _plain_contrast(*zip(*rows)) if rows else _plain_contrast([], [], [], [])
    return out


def _last_by(rows: list, keyf) -> dict:
    out = {}
    for r in rows:
        out[keyf(r)] = r
    return out


def _plain_q4_units(out: Path, feature: str, ah: bool) -> list:
    w, f = feature.split(".", 1)
    pulls = _last_by(_read_jsonl(out / "pull_a.jsonl"), lambda r: (r["date"], r["symbol"]))
    units = []
    for c in _read_jsonl(out / "cohort_a.jsonl"):
        p = pulls.get((c["date"], c["symbol"]))
        if c.get("held") or p is None:
            continue
        ctl, oc, tp = c.get("controls") or {}, c.get("outcomes") or {}, c.get("t_pmh") or {}
        drops = set(c.get("drops") or [])
        price = _num(ctl.get("cut_px" if ah else "pm_last"))
        bucket = ctl.get("price_bucket" if ah else "pm_price_bucket")
        fw = (p.get("features") or {}).get(w) or {}
        if drops & {"no_d1_bars", "split"} or (ah and "no_cut_px" in drops) or (not ah and not np.isfinite(price)):
            continue
        if (c.get("listed") or {}).get(AH_CELL if ah else PM_CELL):
            continue
        if p.get("error") or p.get("rate_limited") or fw.get("failed") is True or fw.get("truncated") is True:
            continue
        if not _num(fw.get("share_time_valid")) > 0 or bucket is None:
            continue
        filled = bool(tp.get("filled"))
        ya = _num(tp.get("r_net")) if filled else 0.0
        if tp.get("why") == "no_pm":
            ya = float("nan")
        units.append({"date": c["date"], "bucket": int(bucket), "half": c["half"], "stratum": str(int(bucket)),
                      "x": _num(fw.get(f)), "y_before": _num(oc.get("nd_high_vs_cut_pct" if ah else "nd_open_to_high_pct")),
                      "y_after": ya})
    return units


def _plain_q2_units(out: Path, feature: str) -> list:
    w, f = feature.split(".", 1)
    pulls = _last_by(_read_jsonl(out / "pull_q2.jsonl"), lambda r: (r["date"], r["symbol"], r["kind"]))
    units = []
    for c in _read_jsonl(out / "cohort_q2.jsonl"):
        p = pulls.get((c["date"], c["symbol"], c["kind"]))
        if p is None or p.get("error") or p.get("rate_limited"):
            continue
        fw = (p.get("features") or {}).get(w) or {}
        bucket = B.price_bucket(c.get("trigger"))
        if fw.get("truncated") is True or not _num(fw.get("share_time_valid")) > 0 or bucket is None:
            continue
        tr = c.get("trade") or {}
        w15 = tr.get("win15")
        filled = bool(tr.get("filled"))
        units.append({"date": c["date"], "bucket": int(bucket), "half": c["half"],
                      "stratum": f"{int(bucket)}|{c['kind']}|{c.get('rang')}", "x": _num(fw.get(f)),
                      "y_before": float("nan") if w15 is None else float(bool(w15)),
                      "y_after": _num(tr.get("r_net")) if filled else 0.0})
    return units


INDEPENDENT_CELLS = ("Q4-AH", "Q4-PM", "Q2-L")      # the lean cells: strata need no rank assignment


def independent_check(out: Path, art: dict) -> dict:
    """Catches a WIRING error the determinism re-run cannot: (1) every primary's gates re-derived by `B.gates` from
    its stored blocks and its word by `B.word`, each Q verdict by `B.weaker`; (2) for the lean cells, the kept units,
    the IS edges, the labelled / contributing counts and both sides' effects re-read from the raw JSONL with plain
    Python (one rounding unit of tolerance on numbers)."""
    tol = float(f"1e-{B.DP}")                          # one rounding unit of a stored number
    bad: list = []
    cells = {cid: c for q in ("q4", "q5", "q2") for cid, c in ((art.get(q) or {}).get("primary") or {}).items()}
    for cid, c in cells.items():
        g = json.loads(json.dumps(B.gates(c), default=bool))
        if g != c.get("gates"):
            bad.append(f"{cid}.gates")
        wd, reasons, would = B.word(c["gates"])
        if [wd, list(reasons), would] != [c.get("word"), list(c.get("reasons") or []), c.get("would_be")]:
            bad.append(f"{cid}.word")
    for q, v in (art.get("verdicts") or {}).items():
        if q != "Q1" and v.get("cells") and B.weaker(v["cells"].values()) != v.get("word"):
            bad.append(f"{q}.verdict")

    def near(a, b) -> bool:
        if a is None or b is None:
            return a is None and b is None
        return abs(float(a) - float(b)) <= tol

    for cid in INDEPENDENT_CELLS:
        c = cells.get(cid)
        if c is None:
            continue
        units = (_plain_q2_units(out, c["feature"]) if cid.startswith("Q2")
                 else _plain_q4_units(out, c["feature"], ah=cid.endswith("AH")))
        pc = _plain_cell(units)
        if pc["units"] != (c.get("n") or {}).get("units"):
            bad.append(f"{cid}.n.units")
        se = c.get("edges") or {}
        if set(se) != set(pc["edges"]) or any(len(se[k]) != len(v) or not all(near(a, b) for a, b in zip(se[k], v))
                                              for k, v in pc["edges"].items()):
            bad.append(f"{cid}.edges")
        for side in B.SIDES:
            st, mine = c.get(side) or {}, pc[side]
            for k in ("contrib_top", "contrib_bottom", "dates_contrib", "labelled_top", "labelled_bottom"):
                if st.get(k) != mine[k]:
                    bad.append(f"{cid}.{side}.{k}")
            if not near(st.get("effect"), None if mine["effect"] is None else B._r(mine["effect"])):
                bad.append(f"{cid}.{side}.effect")
    return {"cells_word_checked": sorted(cells), "cells_recomputed": [c for c in INDEPENDENT_CELLS if c in cells],
            "mismatches": bad}


def stage_verify(args, out: Path, clock) -> int:
    art = json.loads((out / "measured.json").read_text())
    if art.get("smoke"):
        log.error("verify refuses a smoke artefact (exit %d)", B.EXIT_SMOKE)
        return B.EXIT_SMOKE
    again = analyze(out, draws=art["draws"], seed=art["seed"])
    a = {k: v for k, v in art.items() if k not in VOLATILE}
    b = {k: v for k, v in json.loads(json.dumps(again)).items() if k not in VOLATILE}
    bad = sorted(k for k in a if a.get(k) != b.get(k))
    ind = independent_check(out, art)
    ok = not bad and not ind["mismatches"]
    _write_json(out / "verify_done.json", {"mismatched_keys": bad, "independent": ind, "ok": ok})
    log.info("verify: determinism %s; independent re-read %s", "reproduced" if not bad else f"MISMATCH in {bad}",
             "agrees" if not ind["mismatches"] else f"MISMATCH in {ind['mismatches']}")
    return 0 if ok else 1


def stage_render(args, out: Path, clock) -> int:
    art = json.loads((out / "measured.json").read_text())
    if art.get("smoke"):
        log.error("render refuses a smoke artefact (exit %d)", B.EXIT_SMOKE)
        return B.EXIT_SMOKE
    (out / "render.md").write_text(B.render(art), encoding="utf-8")
    return 0


HANDLERS = {"cohort": stage_cohort, "pull": stage_pull, "pull-q2": stage_pull_q2, "pull-q1": stage_pull_q1,
            "placebo": stage_placebo, "analyze": stage_analyze, "verify": stage_verify, "render": stage_render}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Book lean edge study (read-only; measure only).")
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scan-dump", default=None)
    ap.add_argument("--limit-dates", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--tier", choices=("A", "B"), default="A")
    ap.add_argument("--draws", type=int, default=RS.DRAWS_DEFAULT)
    ap.add_argument("--seed", type=int, default=B.SEED)
    ap.add_argument("--prereg-sha", default=None)
    ap.add_argument("--prereg", default="/in/prereg.md")
    ap.add_argument("--work-root", default="/work")
    ap.add_argument("--freeze", default=B.FREEZE_DATE)
    ap.add_argument("--no-floats", dest="floats", action="store_false")
    return ap.parse_args(argv)


def main(argv=None, *, now=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    clock = _clock(now)
    if RS.refused_window(clock()):
        log.error("inside the house refusal window 09:00-16:30 ET — resume after (exit %d)", B.EXIT_REFUSED)
        return B.EXIT_REFUSED
    RS.block_writes()
    rc = engine_guard(args.work_root)
    if rc:
        return rc
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rc = HANDLERS[args.stage](args, out, clock)
    if RS.ATTEMPTED:
        log.error("blocked write attempts: %s (exit %d)", sorted(set(RS.ATTEMPTED)), B.EXIT_WRITE)
        return B.EXIT_WRITE
    return rc


if __name__ == "__main__":
    sys.exit(main())
