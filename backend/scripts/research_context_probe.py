#!/usr/bin/env python
"""Research context — the sub-second READ-ONLY dump (spec 2026-12-24 §3.1 step 1, §4.4a; WP-5). RESEARCH ONLY.

Runs inside the live api container piped on stdin (the container runs origin/main, so this file imports NOTHING from
`research_context`; the pieces it needs are re-implemented here and a repo test pins them equal):

    docker exec -i -w /app cheetah-market-app-api-1 python - --date 2026-12-24 < backend/scripts/research_context_probe.py

What it reads (find / find_one only, small projections, never a whole-collection load, never a write, never a fetch):
  * the session's alert rows of `gajjala_alerts`, `luk_alerts`, `luk_short_alerts` through the KEY ALLOW-LIST
    (`state` / `result` are never read into an alert dump);
  * `gajjala_halts` rows of those names (date, symbol, first_halt_time only);
  * `companies` docs of those names (symbol, sector, industry, refreshed_at only, healed by the app's own
    `companies.sector_overrides.apply`, as `get_many_cached` serves them) — sector labels are TODAY's;
  * the `si_share_basis.splits` sub-doc of those names (status ok only: since, rows, read_at) — the split list the
    rebuilt row checks its daily bars against (§2.2 #6); a name without one is "split list not read";
  * the rule segment of each strategy at capture (§2.6): its constants by value + the detector / break-rule file bytes;
  * the §4.4a timing fields → the `latency` block (entry_bar_t, claimed_at, ordered_at, fill_t, fill_px, notional,
    order_source, push_history ts and receipts[].at — no push title, body or user);
  * `--bars SYM`: one symbol's price-cache doc and its intraday-cache days (export step, outside regular hours).
Prints one JSON object to stdout. Never prints an env value, a key or a token.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import sys
from datetime import date, datetime, time, timedelta, timezone

from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
PROBE_VERSION = "rc1-probe-1"

COLL = {"gajjala": "gajjala_alerts", "luk_long": "luk_alerts", "luk_short": "luk_short_alerts"}
HALTS = "gajjala_halts"
LANE = "gajjala_lane"
PUSH_HISTORY = "push_history"
PRICE_CACHE = "price_cache"
INTRADAY_CACHE = "intraday_cache"
COMPANIES = "companies"                                       # = companies.store get_many_cached's collection
COMPANY_KEYS = ("symbol", "sector", "industry", "refreshed_at")
SHARE_BASIS = "si_share_basis"                                # = short_interest.share_basis.SB_COLL (pinned)
SPLIT_SUB_KEYS = ("status", "since", "rows", "read_at")
SPLIT_ROW_KEYS = ("execution_date", "split_from", "split_to")
PUSH_KINDS = ("gajjala_setup", "luk_setup")                   # = GG5.push_kind_setup, LC.LUK_KIND (test pins)
SHADOW = "SHADOW:"                                            # = catalysts.medical.alerts.SHADOW_CLAIM_PREFIX (pinned)
GG_PREFIX = "GG:"                                             # = research_context.constants.GG_SIGNAL_PREFIX (pinned)
LUK_PREFIX = "LUK:"                                           # = chart_maps.luk.variant.LUK.claim_prefix + ":" (pinned)
GG_NON_SIGNAL = ("GGD:", "GGX:", "GGS:")                      # = research_context.constants (pinned)
ALLOWED_ALERT_KEYS = ("_id", "date", "symbol", "setup", "side", "frame", "entry_bar_t", "trigger", "stop", "price",
                      "risk_pct", "at", "claimed_at", "mode", "break_on", "break_close", "gg_like")   # = snapshot (pinned)
LATENCY_ALERT_KEYS = ("_id", "date", "symbol", "frame", "entry_bar_t", "claimed_at", "state")
LANE_KEYS = ("_id", "ordered_at", "fill_t", "fill_px", "notional", "order_source")
SEGMENT_SPECS = {                                             # = research_context.snapshot.SEGMENT_SPECS (pinned)
    "gajjala": ("chart_maps.gajjala.constants", ("chart_maps/gajjala/detectors.py", "chart_maps/gajjala/break_rule.py")),
    "luk_long": ("chart_maps.luk.constants", ("chart_maps/luk/detectors.py",)),
    "luk_short": ("chart_maps.luk.constants", ("chart_maps/luk/shorts.py", "chart_maps/luk/short_gate.py")),
}
ROW_CAP = 20000                                               # MINE — engineering cap per read (a dump, never a rule)
BARS_KEEP = 300                                               # MINE — daily bars exported per symbol (beta 60 + EMA warm-up)
EXIT_REFUSED = 3


class ReadOnlyError(PermissionError):
    pass


class _RO:
    """find / find_one only; everything else raises before the wrapped handle is touched."""

    def __init__(self, coll):
        object.__setattr__(self, "_c", coll)

    def find(self, *a, **k):
        return self._c.find(*a, **k)

    def find_one(self, *a, **k):
        return self._c.find_one(*a, **k)

    def __getattr__(self, name):
        raise ReadOnlyError(f"{name} refused: the probe is read-only")


class RODb:
    def __init__(self, db):
        object.__setattr__(self, "_db", db)

    def __getitem__(self, name):
        return _RO(self._db[name])

    def __getattr__(self, name):
        raise ReadOnlyError(f"db.{name} refused: the probe is read-only")


# ── rule segment (§2.6) — the same maths as research_context.snapshot (pinned) ─────────────────────────────────────
_SKIP = object()


def _canon(v):
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return repr(v) if not math.isfinite(v) else v
    if isinstance(v, (list, tuple)):
        out = [_canon(x) for x in v]
        return _SKIP if any(x is _SKIP for x in out) else out
    if isinstance(v, (set, frozenset)):
        out = [_canon(x) for x in v]
        if any(x is _SKIP for x in out):
            return _SKIP
        return sorted(out, key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(v, dict):
        out = {str(k): _canon(x) for k, x in v.items()}
        return _SKIP if any(x is _SKIP for x in out.values()) else out
    return _SKIP


def constants_by_value(module):
    out = {}
    for name in sorted(dir(module)):
        if name.startswith("_") or not name.isupper():
            continue
        v = _canon(getattr(module, name))
        if v is _SKIP:
            continue
        out[name] = v
    return out


def segment_hash(consts, sources):
    h = hashlib.sha256()
    h.update(json.dumps(consts, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8"))
    for name in sorted(sources):
        h.update(b"\0" + name.encode("utf-8") + b"\0")
        h.update(hashlib.sha256(sources[name]).hexdigest().encode("ascii"))
    return h.hexdigest()


def rule_segments(app_root):
    out = {}
    for strat, (mod, files) in SEGMENT_SPECS.items():
        try:
            consts = constants_by_value(importlib.import_module(mod))
            srcs = {}
            for f in files:
                with open(os.path.join(app_root, f), "rb") as fh:
                    srcs[f] = fh.read()
            out[strat] = {"hash": segment_hash(consts, srcs), "basis": "at_capture"}
        except Exception as exc:                               # noqa: BLE001
            out[strat] = {"hash": None, "basis": "at_capture", "error": type(exc).__name__}
    return out


# ── helpers ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _plain(x):
    """JSON-safe: datetimes → ISO, ObjectId / others → str, NaN → None."""
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if x is None or isinstance(x, (bool, int, str)):
        return x
    return str(x)


def _proj(keys):
    return {k: 1 for k in keys}


def _bare(_id):
    return _id[len(SHADOW):] if isinstance(_id, str) and _id.startswith(SHADOW) else _id


def is_signal_id(_id, strategy):
    if not isinstance(_id, str) or not _id or "#" in _id:
        return False
    b = _bare(_id)
    if strategy == "gajjala":
        return b.startswith(GG_PREFIX) and not any(b.startswith(p) for p in GG_NON_SIGNAL)
    if strategy == "luk_long":
        return b.startswith(LUK_PREFIX)
    return True


def _allow(doc):
    out = {k: doc.get(k) for k in ALLOWED_ALERT_KEYS if k in doc}
    gl = out.get("gg_like")
    if isinstance(gl, dict):
        keep = {k: gl.get(k) for k in ("entry_bar_t", "as_of") if k in gl}
        ch = gl.get("checks")
        if isinstance(ch, list):
            keep["checks"] = [{k: c.get(k) for k in ("key", "ok", "value", "bars", "need") if k in c}
                              for c in ch if isinstance(c, dict) and c.get("key") == "ema_hold"]
        out["gg_like"] = keep
    return out


def _day_bounds_epoch(d0, d1):
    a = datetime.combine(d0, time(0), tzinfo=ET).timestamp()
    b = datetime.combine(d1 + timedelta(days=1), time(0), tzinfo=ET).timestamp()
    return int(a), int(b)


# ── the dump ───────────────────────────────────────────────────────────────────────────────────────────────────────
def dump(db, D, *, app_root=".", latency_since=None, now=None):
    """The session's dump (alerts, halts, rule segments, latency rows). `db` is wrapped read-only here."""
    ro = RODb(db)
    day = date.fromisoformat(str(D)[:10])
    since = date.fromisoformat(str(latency_since)[:10]) if latency_since else day
    out = {"probe": PROBE_VERSION, "date": day.isoformat(),
           "at_capture": (now or datetime.now(timezone.utc)).isoformat(),
           "rule_segments": rule_segments(app_root), "alerts": {}, "halts": [], "latency": {}}
    syms = set()
    for strat, coll in COLL.items():
        rows = []
        for doc in ro[coll].find({"date": day.isoformat()}, _proj(ALLOWED_ALERT_KEYS)).limit(ROW_CAP):
            if is_signal_id(doc.get("_id"), strat):
                rows.append(_plain(_allow(doc)))
                if doc.get("symbol"):
                    syms.add(str(doc["symbol"]).upper())
        out["alerts"][strat] = rows
    if syms:
        for h in ro[HALTS].find({"date": day.isoformat(), "symbol": {"$in": sorted(syms)}},
                                _proj(("date", "symbol", "first_halt_time"))).limit(ROW_CAP):
            out["halts"].append(_plain({k: h.get(k) for k in ("date", "symbol", "first_halt_time")}))
    out["companies"] = companies(ro, syms)
    out["splits"] = splits(ro, syms)

    lat = {"gajjala": [], "luk_long": [], "luk_short": [], "lane": [], "push": []}
    rng = {"$gte": since.isoformat(), "$lte": day.isoformat()}
    gg_ids = []
    for doc in ro[COLL["gajjala"]].find({"date": rng, "state": "pushed"}, _proj(LATENCY_ALERT_KEYS)).limit(ROW_CAP):
        _id = doc.get("_id")
        if isinstance(_id, str) and _id.startswith(GG_PREFIX) and "#" not in _id:
            lat["gajjala"].append(_plain({k: doc.get(k) for k in LATENCY_ALERT_KEYS}))
            gg_ids.append(_id)
    for strat in ("luk_long", "luk_short"):
        for doc in ro[COLL[strat]].find({"date": rng}, _proj(LATENCY_ALERT_KEYS)).limit(ROW_CAP):
            if is_signal_id(doc.get("_id"), strat):
                lat[strat].append(_plain({k: doc.get(k) for k in LATENCY_ALERT_KEYS}))
    if gg_ids:
        for doc in ro[LANE].find({"_id": {"$in": gg_ids}}, _proj(LANE_KEYS)).limit(ROW_CAP):
            lat["lane"].append(_plain({k: doc.get(k) for k in LANE_KEYS}))
    a, b = _day_bounds_epoch(since, day)
    for doc in ro[PUSH_HISTORY].find({"kind": {"$in": list(PUSH_KINDS)}, "ts": {"$gte": a, "$lt": b}},
                                     {"ts": 1, "kind": 1, "receipts": 1, "_id": 0}).limit(ROW_CAP):
        rec = [r.get("at") for r in (doc.get("receipts") or []) if isinstance(r, dict)]
        lat["push"].append(_plain({"ts": doc.get("ts"), "kind": doc.get("kind"), "receipts_at": rec}))
    out["latency"] = lat
    out["counts"] = {k: len(v) for k, v in out["alerts"].items()}
    out["counts"].update({f"latency_{k}": len(v) for k, v in lat.items()})
    out["capped"] = any(v >= ROW_CAP for v in out["counts"].values())
    return out


def _heal(doc):
    """The app's own sector healing (`companies.sector_overrides.apply`, pure), as `get_many_cached` serves a doc."""
    try:
        from companies import sector_overrides
    except Exception:                                          # noqa: BLE001
        return doc, False
    return sector_overrides.apply(doc), True


def companies(ro, syms):
    """{SYM: {symbol, sector, industry, refreshed_at, healed}} for the names on file (absent = no doc on file)."""
    out = {}
    if not syms:
        return out
    for doc in ro[COMPANIES].find({"symbol": {"$in": sorted(syms)}}, _proj(COMPANY_KEYS)).limit(ROW_CAP):
        d, healed = _heal({k: doc.get(k) for k in COMPANY_KEYS})
        s = str((d or {}).get("symbol") or "").upper()
        if s:
            out[s] = _plain(dict({k: (d or {}).get(k) for k in COMPANY_KEYS}, healed=healed))
    return out


def splits(ro, syms):
    """{SYM: {status, since, rows, read_at}} — only a split list read ok (a failed or absent one is not served)."""
    out = {}
    if not syms:
        return out
    for doc in ro[SHARE_BASIS].find({"_id": {"$in": sorted(syms)}}, {"splits": 1}).limit(ROW_CAP):
        sp = doc.get("splits")
        if not isinstance(sp, dict) or sp.get("status") != "ok" or not isinstance(sp.get("rows"), list):
            continue
        sub = {k: sp.get(k) for k in SPLIT_SUB_KEYS}
        sub["rows"] = [{k: r.get(k) for k in SPLIT_ROW_KEYS} for r in sp["rows"] if isinstance(r, dict)]
        out[str(doc.get("_id")).upper()] = _plain(sub)
    return out


def bars(db, sym, D, *, sessions=None):
    """Export step: one symbol's price-cache doc (last BARS_KEEP bars, cached_at) and its intraday-cache days."""
    ro = RODb(db)
    s = str(sym).strip().upper()
    out = {"symbol": s, "date": str(D)[:10], "daily": None, "intraday": {}}
    doc = ro[PRICE_CACHE].find_one({"symbol": s}, {"cached_at": 1, "bars": 1, "_id": 0})
    if doc:
        out["daily"] = _plain({"cached_at": doc.get("cached_at"), "bars": (doc.get("bars") or [])[-BARS_KEEP:]})
    days = list(sessions or []) + [str(D)[:10]]
    for d in sorted(set(days)):
        r = ro[INTRADAY_CACHE].find_one({"symbol": s, "date": d}, {"bars": 1, "cached_at": 1, "_id": 0})
        if r:
            out["intraday"][d] = _plain({"cached_at": r.get("cached_at"), "bars": r.get("bars") or []})
    return out


def _connect():
    from pymongo import MongoClient
    client = MongoClient(os.getenv("MONGO_URL", "mongodb://localhost:27017"), serverSelectionTimeoutMS=2000)
    return client[os.getenv("MONGO_DB", "cheetah")]


def main(argv=None):
    ap = argparse.ArgumentParser(description="research context — read-only dump (no write, no fetch)")
    ap.add_argument("--date", required=True)
    ap.add_argument("--latency-since", default=None)
    ap.add_argument("--bars", default=None, help="export one symbol's cached bars")
    ap.add_argument("--sessions", default="", help="comma-separated prior sessions for --bars")
    ap.add_argument("--app-root", default=".")
    args = ap.parse_args(argv)
    db = _connect()
    if args.bars:
        res = bars(db, args.bars, args.date, sessions=[s for s in args.sessions.split(",") if s])
    else:
        res = dump(db, args.date, app_root=args.app_root, latency_since=args.latency_since)
    json.dump(res, sys.stdout, sort_keys=True, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
