"""Probe the 🪫 Oversold tab on the real caches. READ-ONLY, cache-only.

The re-runnable check behind the numbers in `docs/chart_maps/oversold_tab_2026_12_09.md` (spec §4.2 / §4.4). Run it in
a THROWAWAY container only — never in the live api / cron / frontend containers, never on ports 8000 / 5173:

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -v <tree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \\
      -v <outdir>:/out -w /out cheetah-api:latest python -u /app/scripts/oversold_tab_probe.py

READ-ONLY BY CONSTRUCTION, set up BEFORE any app import can connect (the fallen_tab_probe recipe):
  * every pymongo write method is a RECORDED no-op in this process (`create_index` returns a name so the
    connection helpers still work — `prices._get_mongo` runs one on first use);
  * every socket connect other than the Mongo host is REFUSED and recorded;
  * `prices.bulk_snapshot` -> {} and `prices.load_prices` -> the cached frame only, so no provider can be called.

What it does: ONE cold `oversold_tab.cached_or_warm(sync=True)` (frames read vs compute, peak RSS), 20 warm
requests timed the way the route serves them — `served()` + `rotation.api._scrub` + JSON encode of the payload
(`warm_request_median_ms`; the memo lookup alone is `warm_lookup_median_ms` and is NOT a request time) — then ONE more
build with an EMPTY seed. Writes to /out:
  oversold_payload_owner.json, oversold_payload_public.json, oversold_probe_summary.json = counts of the three views
  (owner ETFs hidden / owner ETFs shown / public), the SOXL row, `held` by state x (his lists / scan-only), every
  price-jump name with its pair AND the RSI-14 its raw series would have read, the listed rows' last close under $5 /
  under $1 (a description for his call #7 — not a rule of the tab), `public_equals_empty_seed`, timings, payload bytes,
  attempted writes (each recorded call by `collection.method`, with the non-`create_index` ones listed apart — the
  expected set is the idempotent `create_index` of every Mongo helper the build reaches, e.g. `price_cache` via
  `sepa.prices._get_mongo` and `portfolio_holdings` via `growth.tracker._db` -> `portfolio.store`), refused connects.

🩳 2026-12-09: the cold build's short-interest read is timed apart (`timings.si_read_s`; `compute_s` = cold - frames -
si); `summary.si` = the build's si_meta state / today / cut and, per view, the si_view state, counts, settlements, next
due day, past_due and the first 10 of its order; `warm_request_no_si_median_ms` / `payload_bytes.owner_no_si` = the
SAME owner payload with `si`, `si_view` and `lines.short_interest` removed (a like-for-like encode cost). The SI read
is Mongo finds only (the SI client's first connect adds two idempotent `create_index` calls, recorded no-ops here).

Not a study: a count and a timing; no placebo applies. UNMEASURED.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import socket
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ET = ZoneInfo("America/New_York")
OUT = Path(os.environ.get("OVERSOLD_PROBE_OUT", "/out"))
WRITE_METHODS = ("insert_one", "insert_many", "update_one", "update_many", "replace_one",
                 "delete_one", "delete_many", "find_one_and_update", "find_one_and_replace",
                 "find_one_and_delete", "bulk_write", "create_index", "create_indexes",
                 "drop", "drop_index", "drop_indexes", "rename")
EQUAL_KEYS = ("rows", "counts", "cohorts", "unread", "headline", "lines", "si_view")
SI_ORDER_HEAD = 10                  # how many of each si_view.order the summary prints — display, not a rule
CLOSE_BANDS = (5.0, 1.0)            # a DESCRIPTION for his call #7 (spec §7) — not a rule of the tab
WARM_CALLS = 20
ATTEMPTED: list = []
REFUSED: list = []


def block_writes() -> None:
    """Every pymongo write method -> a recorded no-op (the resiliency_study pattern)."""
    from pymongo.collection import Collection

    def _make(name):
        def _noop(self, *a, **k):
            ATTEMPTED.append(f"{getattr(self, 'name', '?')}.{name}")
            return "blocked_index" if name == "create_index" else None
        return _noop
    for m in WRITE_METHODS:
        if hasattr(Collection, m):
            setattr(Collection, m, _make(m))


def block_network() -> None:
    """Refuse every connect except the Mongo host (and unix sockets)."""
    host = urlparse(os.environ.get("MONGO_URL", "mongodb://mongo:27017")).hostname or "mongo"
    try:
        allowed = {host, socket.gethostbyname(host)}
    except OSError:
        allowed = {host}
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def _ok(addr):
        try:
            return addr[0] in allowed
        except Exception:                                       # noqa: BLE001
            return False

    def connect(self, addr):
        if self.family == socket.AF_UNIX or _ok(addr):
            return real_connect(self, addr)
        REFUSED.append(str(addr))
        raise ConnectionRefusedError(f"refused by oversold_tab_probe: {addr}")

    def connect_ex(self, addr):
        if self.family == socket.AF_UNIX or _ok(addr):
            return real_connect_ex(self, addr)
        REFUSED.append(str(addr))
        return 111
    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex


def stub_providers() -> None:
    from sepa import prices

    def _no_snapshot(*a, **k):
        return {}

    def _cached_only(symbol, *a, **k):
        return prices.bulk_cached_frames([symbol]).get(str(symbol or "").upper())
    prices.bulk_snapshot = _no_snapshot
    prices.load_prices = _cached_only


def _peak_rss_mb() -> float | None:
    try:
        import resource
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / 1024.0 / (1024.0 if sys.platform == "darwin" else 1.0), 1)
    except Exception:                                           # noqa: BLE001
        return None


def _json(obj) -> str:
    from rotation.api import _scrub
    return json.dumps(_scrub(obj), allow_nan=False, default=str)


def _view_counts(v: dict) -> dict:
    rows = v.get("rows") or []
    out = dict(v.get("counts") or {})
    out["per_cohort"] = {c["key"]: c.get("listed") for c in v.get("cohorts") or []}
    for band in CLOSE_BANDS:
        out[f"close_under_{band:g}"] = sum(1 for r in rows if r.get("close") is not None and r["close"] < band)
    return out


def _no_si(payload: dict) -> dict:
    """The same payload with `si` (every row), `si_view` and `lines.short_interest` removed. Never mutates."""
    out = {k: v for k, v in (payload or {}).items() if k != "si_view"}
    if isinstance(out.get("rows"), list):
        out["rows"] = [{k: v for k, v in r.items() if k != "si"} if isinstance(r, dict) else r for r in out["rows"]]
    if isinstance(out.get("lines"), dict):
        out["lines"] = {k: v for k, v in out["lines"].items() if k != "short_interest"}
    return out


def _si_summary(entry: dict, views: dict) -> dict:
    meta = entry.get("si_meta") if isinstance(entry.get("si_meta"), dict) else {}
    per = {}
    for k, v in views.items():
        siv = v.get("si_view") or {}
        per[k] = {"state": siv.get("state"), "counts": siv.get("counts"), "settlements": siv.get("settlements"),
                  "next_due_on": siv.get("next_due_on"), "past_due": siv.get("past_due"),
                  "order_head": list(siv.get("order") or [])[:SI_ORDER_HEAD]}
    return {"meta_state": meta.get("state"), "today": meta.get("today"), "cut_pct": meta.get("cut_pct"),
            "views": per}


def run(now: datetime, *, warm_calls: int = WARM_CALLS) -> tuple:
    """(summary, {"owner": payload, "public": payload}). Reads only; writes nothing (main() writes the files)."""
    from chart_maps import oversold_tab as OT
    from supply_demand import key_levels as KL

    frames_s = [0.0]
    si_s = [0.0]
    real_frames = OT._frames_source
    real_si = OT._si_source

    def _timed_frames(syms):
        t = time.perf_counter()
        try:
            return real_frames(syms)
        finally:
            frames_s[0] += time.perf_counter() - t

    def _timed_si(syms, today):
        t = time.perf_counter()
        try:
            return real_si(syms, today)
        finally:
            si_s[0] += time.perf_counter() - t
    OT._frames_source = _timed_frames
    OT._si_source = _timed_si
    try:
        t0 = time.perf_counter()
        got = OT.cached_or_warm(now=now, sync=True)
        cold = time.perf_counter() - t0
    finally:
        OT._frames_source = real_frames
        OT._si_source = real_si
    entry = got["entry"]
    rss = _peak_rss_mb()

    warm_lookup, warm_request, warm_no_si = [], [], []
    for _ in range(max(1, int(warm_calls))):
        t = time.perf_counter()
        got_w = OT.served(now=now, include_long_term=True)
        t_lookup = time.perf_counter()
        _json(got_w).encode("utf-8")                    # the route: JSONResponse(_scrub(served(...)))
        t_done = time.perf_counter()
        bare = _no_si(got_w)
        t_bare = time.perf_counter()
        _json(bare).encode("utf-8")                     # like for like: the same payload without the 🩳 keys
        t_bare_done = time.perf_counter()
        warm_lookup.append((t_lookup - t) * 1000.0)
        warm_request.append((t_done - t) * 1000.0)
        warm_no_si.append(((t_lookup - t) + (t_bare_done - t_bare)) * 1000.0)
    owner = OT.served(now=now, include_long_term=True)
    public = OT.served(now=now)

    views = {"owner_etfs_hidden": OT.view(entry, include_long_term=True),
             "owner_etfs_shown": OT.view(entry, include_long_term=True, include_etfs=True),
             "public": OT.view(entry)}

    session = datetime.fromisoformat(entry["session_iso"]).date()
    empty = OT.build(session, seed_fn=lambda: {"categories": []})
    pub_empty = OT.view(empty)
    equal = all(json.loads(_json(views["public"][k])) == json.loads(_json(pub_empty[k])) for k in EQUAL_KEYS)

    lists = set(OT.LIST_COHORTS)
    held = {s: {"his_lists": 0, "scan_only": 0} for s in OT.STATES if s != "ok"}
    for h in entry["held"]:
        side = "his_lists" if lists & set(h["cohorts"]) else "scan_only"
        held.setdefault(h["state"], {"his_lists": 0, "scan_only": 0})[side] += 1

    jumps = []
    sus = [h["symbol"] for h in entry["held"] if h["state"] == "suspect"]
    if sus:
        frames = OT._frames_source(sus)
        for h in [h for h in entry["held"] if h["state"] == "suspect"]:
            good = OT.clean_frame(KL.closed_frame(frames.get(h["symbol"]), session))
            pair = OT.FAL._suspect(good) if good is not None else None
            raw = OT.RSI.rsi_wilder([float(x) for x in good["close"].tolist()], OT.WILDER_PERIOD) \
                if good is not None else None
            jumps.append({"symbol": h["symbol"], "cohorts": list(h["cohorts"]), "pair": pair,
                          "reason": h["reason"], "raw_rsi14": raw})

    soxl = [r for r in views["owner_etfs_hidden"]["rows"] if r["symbol"] in OT.PINNED]
    summary = {
        "now": now.isoformat(), "session": entry["session_iso"],
        "expected_as_of": views["public"]["expected_as_of"], "scan_as_of": views["public"]["scan_as_of"],
        "scan_ahead": views["public"]["scan_ahead"], "cohort_meta": entry.get("cohort_meta"),
        "views": {k: _view_counts(v) for k, v in views.items()},
        "soxl_row": soxl[0] if soxl else None,
        "held": held, "price_jumps": jumps,
        "public_equals_empty_seed": bool(equal),
        "si": _si_summary(entry, views),
        "timings": {"cold_build_s": round(cold, 2), "frames_read_s": round(frames_s[0], 2),
                    "si_read_s": round(si_s[0], 3),
                    "compute_s": round(cold - frames_s[0] - si_s[0], 2),
                    "warm_request_median_ms": round(statistics.median(warm_request), 2),
                    "warm_request_no_si_median_ms": round(statistics.median(warm_no_si), 2),
                    "warm_lookup_median_ms": round(statistics.median(warm_lookup), 2),
                    "warm_calls": len(warm_request)},
        "peak_rss_mb": rss,
        "payload_bytes": {"owner": len(_json(owner).encode("utf-8")), "public": len(_json(public).encode("utf-8")),
                          "owner_no_si": len(_json(_no_si(owner)).encode("utf-8"))},
        "rows": {"owner": len(owner.get("rows") or []), "public": len(public.get("rows") or [])},
        "attempted_writes": sorted(set(ATTEMPTED)), "attempted_write_count": len(ATTEMPTED),
        "attempted_write_calls": dict(sorted(collections.Counter(ATTEMPTED).items())),
        "attempted_non_index_writes": sorted({a for a in ATTEMPTED if not a.endswith(".create_index")}),
        "refused_connects": list(REFUSED),
    }
    return summary, {"owner": owner, "public": public}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Probe the Oversold tab (read-only).")
    ap.add_argument("--now", default=None, help="ISO datetime in ET (default: now)")
    args = ap.parse_args(argv)

    block_network()
    block_writes()
    stub_providers()

    now = (datetime.fromisoformat(args.now).replace(tzinfo=ET) if args.now else datetime.now(ET))
    OUT.mkdir(parents=True, exist_ok=True)
    summary, payloads = run(now)
    (OUT / "oversold_payload_owner.json").write_text(_json(payloads["owner"]), encoding="utf-8")
    (OUT / "oversold_payload_public.json").write_text(_json(payloads["public"]), encoding="utf-8")
    (OUT / "oversold_probe_summary.json").write_text(_json(summary), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("session", "expected_as_of", "views", "public_equals_empty_seed", "si",
                                              "timings", "peak_rss_mb", "payload_bytes", "attempted_write_calls",
                                              "attempted_non_index_writes", "refused_connects")},
                     default=str, indent=2))
    ok = (summary["public_equals_empty_seed"] and not summary["refused_connects"]
          and not summary["attempted_non_index_writes"])
    return 0 if ok else 1


if __name__ == "__main__":                                   # pragma: no cover
    raise SystemExit(main())
