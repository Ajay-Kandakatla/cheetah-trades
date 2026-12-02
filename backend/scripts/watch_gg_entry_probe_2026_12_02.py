"""🎯 GG's own entry on the 👀 Watch card — the seam probe: the FE golden, the ON/OFF diff and the measured cost
(spec ggentry rev 2 §4.5 `seam`, 2026-12-02).

Ajay 2026-12-02 ~11:50 ET, verbatim (a 👀 Watch card for STEM): "Like stem for example looks really good  to enter but
pull back is what GG rules say.. Show me GG based entry atleast / So I stay away".

  python -m scripts.watch_gg_entry_probe_2026_12_02 --fixture [--write] [--out PATH]
      SEVEN names through the REAL `payload.build` over an in-memory Watch db + an in-memory 🚩 reads store, handed in
      through a replaced `gg_entry._store` AND `tags._store` (so the tags labels and the reads agree). Tile docs come
      from the Watch's own frames path (`bars.build_frames` → `build.tile_update`) over deterministic synthetic minutes.
      Every display sidecar that reads ANOTHER store is set to its documented fault value; any store name that is not
      injected resolves to no handle (never Mongo). Prints the ON/OFF key-for-key diff path list.
  python -m scripts.watch_gg_entry_probe_2026_12_02 --measure
      READ-ONLY (every write method raises). `payload.build` median of BUILD_REPEATS per arm, THREE arms interleaved —
      `gg_entry.ON` False, True, and a second False (the placebo: OFF vs OFF = the noise floor). The added ms with a 95%
      interval of the median paired difference (seeded resample, the seed printed), the placebo with the same interval,
      ms per name, the new find's own ms, the reads finds per GET OFF vs ON, and the coverage counts. Run it ONLY in a
      throwaway container (spec §4.5 step 2), never in cheetah-market-app-api-1.

Display only, UNMEASURED: the numbers are the cost of the build, never a claim about an entry.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import random
import statistics
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
BUILD_REPEATS = 20                    # MINE — probe-only (the vprofile probe's own count): payload.build timings per arm
RESAMPLES = 2000                      # MINE — probe-only: bootstrap resamples of the paired differences
SEED = 20261202                       # MINE — probe-only: the resample seed (printed)
FIXTURE_SESSION = date(2026, 12, 2)
FIXTURE_NOW = datetime(2026, 12, 2, 12, 0, tzinfo=ET)                     # in the pass window
FIXTURE_DATA_START = (9, 0)          # synthetic minutes start here (a smaller golden than 04:00; frames need no premarket)
FIXTURE_DATA_END = (11, 45)           # synthetic minutes end here (every bar closed well before FIXTURE_NOW)
FIXTURE_FLAT_MIN = 5                  # the last minutes sit exactly on `last` (every frame's last close = last)
OUT = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "__fixtures__" / "ggwGgEntry.golden.json")
RS, KF = "reversal_squeeze", "kiss_fly"
K3 = {"key": "k3_vol", "label": "K3 volume dried up in the base", "ok": False}
ALLOWED_DIFF = ("gg_entry", "lines")   # the ONLY keys whose paths may differ between OFF and ON
WRITES = ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "bulk_write", "create_index", "drop")


# ── the seven fixture names (spec §4.5 step 1) ─────────────────────────────────────────────────────────────────────
def _rd(state, trigger, stop, **kw) -> dict:
    """One stored 🚩 setup read with the keys a real one carries (spec §1.5 / §4.1)."""
    r = {"state": state, "trigger": trigger, "stop": stop, "risk_pct": None, "ready": False, "broke": False,
         "missed": [], "unjudged": [], "reason": None, "criteria": [dict(K3)], "entry_bar_t": None,
         "bars_since_entry": None, "as_of_bar_t": "2026-12-02 11:40", "cycles": None, "break_on": "body_close",
         "break_close": None}
    r.update(kw)
    return r


def _stem():
    return _rd("partial", 1.56, 1.43, risk_pct=8.33, broke=True, missed=["k3_vol"], entry_bar_t="2026-12-02 10:40",
               break_close=1.65)


def _kiss_ready():
    return _rd("forming", 1.84, 1.78, risk_pct=3.3, ready=True)


def fixture_names() -> list:
    """[(SYM, setups | None, last)] — setups None = no stored read for the name."""
    return [
        ("STEM", {RS: _stem()}, 1.87),                                                       # row 5 — broke, over
        ("SRTM", {RS: _rd("partial", 0.1882, 0.155, risk_pct=17.6, missed=["k3_vol"])}, 0.1756),   # row 6 — critic's
        ("KFLY", {KF: _kiss_ready()}, 1.80),                                                 # row 4 — gg_enter
        ("OMH", {RS: _rd("partial", 5.50, 4.65, risk_pct=15.5, broke=True, missed=["k3_vol"])}, 4.36),   # row 3
        ("TWOP", {RS: _stem(), KF: _kiss_ready()}, 1.87),                                    # two pairs, ctx, ref
        ("INVD", {RS: _rd("invalid", 2.10, 1.95)}, 2.20),                                    # invalid → no block
        ("NORD", None, 3.30),                                                                # no read → no block
    ]


# ── in-memory collections (no network, no Mongo) ───────────────────────────────────────────────────────────────────
def _get(d, path):
    cur = d
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None, False
        cur = cur[p]
    return cur, True


def _match_val(v, cond, present) -> bool:
    if isinstance(cond, dict) and cond and all(str(k).startswith("$") for k in cond):
        for op, x in cond.items():
            if op == "$in" and v not in x:
                return False
            if op == "$nin" and v in x:
                return False
            if op == "$ne" and v == x:
                return False
            if op == "$exists" and bool(x) != present:
                return False
            if op in ("$gt", "$gte", "$lt", "$lte"):
                if v is None:
                    return False
                try:
                    ok = {"$gt": v > x, "$gte": v >= x, "$lt": v < x, "$lte": v <= x}[op]
                except TypeError:
                    return False
                if not ok:
                    return False
        return True
    return v == cond


def match(d, q) -> bool:
    for k, cond in (q or {}).items():
        if k == "$or":
            if not any(match(d, s) for s in cond):
                return False
        elif k == "$and":
            if not all(match(d, s) for s in cond):
                return False
        else:
            v, present = _get(d, k)
            if not _match_val(v, cond, present):
                return False
    return True


class Coll:
    """The smallest in-memory collection `payload.build` and the 🚩 reads store need."""

    def __init__(self, docs=None):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}

    def find(self, q=None, projection=None):
        return [copy.deepcopy(d) for d in self.docs.values() if match(d, q)]

    def find_one(self, q=None, projection=None):
        got = self.find(q)
        return got[0] if got else None

    def count_documents(self, q=None):
        return len(self.find(q))

    def distinct(self, field):
        return sorted({d.get(field) for d in self.docs.values() if d.get(field) is not None})


# ── the read-only, counting wrappers (measure) ─────────────────────────────────────────────────────────────────────
class ReadOnlyColl:
    """Reads pass through (each `find` / `find_one` counted); every write method raises."""

    def __init__(self, coll, counts=None, name=""):
        self._c, self._counts, self._name = coll, counts, name

    def __getattr__(self, attr):
        if attr in WRITES:
            def refuse(*a, **k):
                raise RuntimeError(f"probe is read-only: {attr} refused")
            return refuse
        return getattr(self._c, attr)

    def _tick(self):
        if self._counts is not None:
            self._counts[self._name] = self._counts.get(self._name, 0) + 1

    def find(self, *a, **k):
        self._tick()
        return self._c.find(*a, **k)

    def find_one(self, *a, **k):
        self._tick()
        return self._c.find_one(*a, **k)


class ReadOnlyDb:
    def __init__(self, db, counts=None):
        self._db, self._counts = db, counts

    def __getitem__(self, name):
        return ReadOnlyColl(self._db[name], self._counts, name)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]


# ── synthetic minutes → the Watch's own tile doc ───────────────────────────────────────────────────────────────────
def _levels(setups) -> list:
    out = []
    for r in (setups or {}).values():
        for k in ("trigger", "stop"):
            v = r.get(k) if isinstance(r, dict) else None
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                out.append(float(v))
    return out


def synthetic_minutes(d: date, last: float, levels: list, seed: int):
    """Deterministic 1-minute bars FIXTURE_DATA_START → FIXTURE_DATA_END ET, UTC-naive index, the loader's session tags. The close
    walks last → under every level → over every level → last, then sits on `last` for FIXTURE_FLAT_MIN minutes, so
    every frame's last close is `last` exactly and every stored level is inside the bars' range."""
    import pandas as pd
    lo = min(levels + [last]) * 0.98
    hi = max(levels + [last]) * 1.02
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *FIXTURE_DATA_START), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *FIXTURE_DATA_END), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    n = len(idx) - FIXTURE_FLAT_MIN
    knots = [(0.0, last), (1 / 3, lo), (2 / 3, hi), (1.0, last)]
    rows, prev = [], last
    for i, ts in enumerate(idx):
        if i >= n:
            c = last
        else:
            x = i / max(1, n - 1)
            (xa, ya), (xb, yb) = next((a, b) for a, b in zip(knots, knots[1:]) if x <= b[0])
            c = ya + (yb - ya) * ((x - xa) / (xb - xa))
            c += (hi - lo) * 0.01 * math.sin((i + seed) / 7.0) * (1 - x)
            c = min(hi, max(lo, c))
        o = prev
        w = (hi - lo) * 0.002
        m = ts.hour * 60 + ts.minute
        rows.append({"open": o, "high": max(o, c) + w, "low": max(1e-6, min(o, c) - w), "close": c,
                     "volume": float(3000 + (i * 37 + seed) % 1900),
                     "session": "premarket" if m < 570 else ("rth" if m < 960 else "afterhours")})
        prev = c
    return pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))


def _at_utc(now: datetime, sec: int) -> datetime:
    return (now.astimezone(timezone.utc) - timedelta(seconds=sec)).replace(tzinfo=None)


def fixture_dbs() -> tuple:
    """(Watch db {name: Coll}, the 🚩 GajjalaStore over in-memory collections)."""
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala import store as GST
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    S, NOW = FIXTURE_SESSION, FIXTURE_NOW
    siso = S.isoformat()
    at = _at_utc(NOW, 60)
    tiles, reads = [], []
    names = fixture_names()
    for i, (sym, setups, last) in enumerate(names):
        fr = B.build_frames(sym, S, NOW, None, synthetic_minutes(S, last, _levels(setups), i + 1), rules=C.FRAMES)
        if fr is None:
            raise SystemExit(f"fixture: no frames built for {sym}")
        _f, upd = BLD.tile_update(sym, fr, S, NOW, "loaded")
        tiles.append({"_id": sym, **upd["$set"], "at": at, "loaded_at": at})
        if setups is not None:
            reads.append({"_id": GST.key(siso, sym), "date": siso, "symbol": sym, "at": at,
                          "setups": copy.deepcopy(setups)})
    syms = [s for s, _r, _l in names]
    added = {s: (at - timedelta(minutes=10 * (i + 1))).isoformat() + "+00:00" for i, s in enumerate(syms)}
    db = {C.COLL_LIST: Coll([{"_id": C.LIST_DOC_ID, "symbols": syms, "added": added}]),
          C.COLL_TILES: Coll(tiles), C.COLL_ALERTS: Coll(),
          C.COLL_STATE: Coll([{"_id": C.STATE_LATEST_ID, "at": _at_utc(NOW, 30), "n_names": len(syms),
                               "n_read": len(syms)}])}
    st = GST.GajjalaStore({n: Coll(reads if n == GST.READS else []) for n in GST.ALL})
    return db, st


def FIXTURE_ENV(C, BC) -> dict:
    """The env the golden is built under (None = unset = the production default): the Watch switch on (pytest's
    conftest assigns it "0"), the bar-close mode at its own default."""
    return {C.ENV_ENABLED: "1", BC.MODE_ENV: None}


# ── the patch set (restored on exit, also on a raise) ──────────────────────────────────────────────────────────────
@contextmanager
def patched(st, *, on: bool, fixture: bool = True):
    """`gg_entry._store` AND `tags._store` → `st`; `gg_entry.ON` → `on`. With `fixture`: every display sidecar that
    reads ANOTHER store → its documented fault value, and a store name that is not injected → no handle."""
    from chart_maps.gajjala import store as GST
    from chart_maps.gajjala_watch import gg_entry as GE
    from chart_maps.gajjala_watch import payload as PL
    from chart_maps.gajjala_watch import tags as TG

    def broker_off(out, state_doc, siso):
        for r in out.get("rows") or []:
            r["broker_text"] = None
        out["broker"] = None

    def sections_off(rows, *a, **k):
        for r in rows:
            r["org"] = None
        return rows, None

    saved, env = [], {}

    def put(mod, name, val):
        saved.append((mod, name, getattr(mod, name)))
        setattr(mod, name, val)

    def put_env(k, v):
        env.setdefault(k, os.environ.get(k))
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        if fixture:                                            # the production switches, whatever the caller's env
            from chart_maps.gajjala import bar_close as BC
            from chart_maps.gajjala_watch import constants as C
            for k, v in FIXTURE_ENV(C, BC).items():
                put_env(k, v)
        put(GE, "_store", lambda: st)
        put(TG, "_store", lambda: st)
        put(GE, "ON", bool(on))
        if fixture:
            put(GST, "_coll", lambda name: None)
            put(PL, "aplus_section", lambda names, siso, **k: {})
            put(PL, "_float_section", lambda names, session, now, tags_by: {})
            put(PL, "_levels_section", lambda *a, **k: {})
            put(PL, "_broker_section", broker_off)
            put(PL, "_sections", sections_off)
            put(PL, "rules_section", lambda *a, **k: ({}, None, {}, None))
            put(PL, "runners_section", lambda *a, **k: (None, {}))
        yield
    finally:
        for mod, name, val in reversed(saved):
            setattr(mod, name, val)
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def fixture_payload(on: bool = True) -> dict:
    """The golden: the REAL payload.build over the seven fixture names, JSON round-tripped (allow_nan=False)."""
    sys.dont_write_bytecode = True
    from chart_maps.gajjala_watch import payload as PL
    db, st = fixture_dbs()
    with patched(st, on=on):
        out = PL.build(FIXTURE_NOW, db=db)
    return json.loads(json.dumps(out, default=str, allow_nan=False, ensure_ascii=False))


def diff_paths(a, b, path="") -> list:
    """Every path where `a` and `b` differ (a key on one side only, a different length, a different leaf)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            p = f"{path}.{k}" if path else str(k)
            if k not in a or k not in b:
                out.append(p)
            else:
                out.extend(diff_paths(a[k], b[k], p))
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [path]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out.extend(diff_paths(x, y, f"{path}[{i}]"))
        return out
    return [] if a == b else [path]


def generic_path(p: str) -> str:
    """rows[3].frames[1].tile.lines → rows[i].frames[j].tile.lines (the doc's shape of a path)."""
    import re
    return re.sub(r"frames\[\d+\]", "frames[j]", re.sub(r"rows\[\d+\]", "rows[i]", p))


def fixture_check(out: dict) -> list:
    from chart_maps.gajjala_watch import gg_entry as GE
    bad = []
    if out.get("state") != "ok":
        bad.append(f"state {out.get('state')}")
    rows = {r["symbol"]: r for r in out.get("rows") or []}
    for sym in ("STEM", "SRTM", "KFLY", "OMH", "TWOP"):
        if not isinstance((rows.get(sym) or {}).get(GE.ROW_KEY), dict):
            bad.append(f"{sym} has no {GE.ROW_KEY} block")
    for sym in ("INVD", "NORD"):
        if GE.ROW_KEY in (rows.get(sym) or {}):
            bad.append(f"{sym} carries a {GE.ROW_KEY} block")
    tones = {ln.get("tone") for r in rows.values() for f in r.get("frames") or []
             for ln in (f.get("tile") or {}).get("lines") or [] if ln.get("kind") == "trigger"}
    if not {GE.TONE_ENTRY, GE.TONE_LEVEL} <= tones:
        bad.append(f"trigger tones {sorted(tones)} — both looks must occur")
    return bad


# ── --measure ─────────────────────────────────────────────────────────────────────────────────────────────────────
def boot_median_ci(diffs, *, seed: int = SEED, n: int = RESAMPLES) -> tuple:
    """(median, lo, hi) — the 95% percentile interval of the median of `diffs` over `n` seeded resamples."""
    xs = [float(x) for x in diffs]
    if not xs:
        return None, None, None
    rng = random.Random(seed)
    meds = sorted(statistics.median(rng.choice(xs) for _ in xs) for _ in range(n))
    return statistics.median(xs), meds[int(0.025 * (n - 1))], meds[int(math.ceil(0.975 * (n - 1)))]


def _ci(label, diffs, out, per=None):
    m, lo, hi = boot_median_ci(diffs)
    tail = f" · per name {m / per:+.2f} ms" if per else ""
    out(f"{label}: median {m:+.1f} ms · 95% interval [{lo:+.1f}, {hi:+.1f}] ms{tail}")


def _reads_store(counts):
    """A GG5 store whose every collection is the REAL one behind a read-only, counting wrapper."""
    from chart_maps.gajjala import store as GST
    real = {n: GST._coll(n) for n in GST.ALL}
    return GST.GajjalaStore({n: ReadOnlyColl(c, counts, n) for n, c in real.items() if c is not None})


def coverage(out_on: dict, docs: dict, now, in_window: bool) -> dict:
    """The coverage counts of the ON body (spec §4.5 step 2)."""
    from chart_maps.gajjala_watch import gg_entry as GE
    rows = [r for r in out_on.get("rows") or [] if isinstance(r, dict)]
    blocks = {r["symbol"]: r[GE.ROW_KEY] for r in rows if isinstance(r.get(GE.ROW_KEY), dict)}
    hist, pairs, outside = {}, {}, {}
    entry = under = nostop = 0
    longest = 0
    for sym, b in blocks.items():
        hist[b.get("state")] = hist.get(b.get("state"), 0) + 1
        drawn = sum(1 for it in b.get("items") or [] if it.get("drawn"))
        pairs[drawn] = pairs.get(drawn, 0) + 1
        entry += sum(1 for it in b.get("items") or [] if it.get("entry"))
        nostop += sum(1 for it in b.get("items") or [] if it.get("stop") is None)
        under += 1 if b.get("state") == "under_stop" else 0
        longest = max(longest, len(b.get("text") or ""))
    for r in rows:
        for f in r.get("frames") or []:
            t = f.get("tile") or {}
            bars = [x for x in t.get("bars") or [] if isinstance(x, dict)]
            hs = [x.get("h") for x in bars if isinstance(x.get("h"), (int, float))]
            ls = [x.get("l") for x in bars if isinstance(x.get("l"), (int, float))]
            if not hs or not ls:
                continue
            lo, hi = min(ls), max(hs)
            span = hi - lo
            for ln in t.get("lines") or []:
                if ln.get("src") == GE.LINE_SRC and (ln["price"] < lo - span or ln["price"] > hi + span):
                    outside[f.get("tf")] = outside.get(f.get("tf"), 0) + 1
    names = [r["symbol"] for r in rows]
    with_read = [s for s in names if str(s).upper() in docs]
    fresh = [s for s in with_read if GE.fresh(docs[str(s).upper()], now, in_window)]
    return {"names": len(names), "with a read": len(with_read), "fresh": len(fresh), "with a block": len(blocks),
            "pairs per card": dict(sorted(pairs.items())), "served state": dict(sorted(hist.items(), key=str)),
            "entry looks": entry, "under-stop": under, "reads with no stop": nostop,
            "lines outside one series-height (per frame)": dict(sorted(outside.items())),
            "longest text (characters)": longest}


def measure(db, now, *, out=print) -> int:
    from chart_maps.gajjala import store as GST
    from chart_maps.gajjala_watch import gg_entry as GE
    from chart_maps.gajjala_watch import payload as PL
    from chart_maps.gajjala_watch import tags as TG
    counts: dict = {}
    wrapped = ReadOnlyDb(db, counts)
    st = _reads_store(counts)
    # Phase-balanced: payload.build alternates fast / slow on every other call (feature OFF too), so a fixed
    # off, on, off2 order puts ON in the other phase. off, on, on2, off2 gives each side one even + one odd slot;
    # the placebo pass runs the SAME four slots with the feature OFF throughout (verify pass 2, 2026-12-02).
    arms = (("off", False), ("on", True), ("on2", True), ("off2", False))
    plac = (("p1", False), ("p2", False), ("p3", False), ("p4", False))
    times = {a: [] for a, _o in arms + plac}
    finds = {}
    bodies = {}
    with patched(st, on=False, fixture=False):
        for arm, on in arms[:2] + arms[3:]:                    # one untimed warm-up per arm, the reads finds counted
            GE.ON = on
            counts.clear()
            bodies[arm] = json.loads(json.dumps(PL.build(now, db=wrapped), default=str, allow_nan=False))
            finds[arm] = counts.get(GST.READS, 0)
        for _ in range(BUILD_REPEATS):                         # the arms interleaved — no drift between them
            for arm, on in arms + plac:
                GE.ON = on
                t0 = time.perf_counter()
                PL.build(now, db=wrapped)
                times[arm].append((time.perf_counter() - t0) * 1000)
        session, _is_today, in_window = PL._session_of(now)
        siso = session.isoformat()[:10]
        names = [r["symbol"] for r in bodies["on"].get("rows") or [] if isinstance(r, dict)]
        ids = [GST.key(siso, s) for s in names]
        find_ms = []
        docs = {}
        for _ in range(BUILD_REPEATS):
            t0 = time.perf_counter()
            docs = TG._find_reads(st, ids, fields=GE.READ_FIELDS)
            find_ms.append((time.perf_counter() - t0) * 1000)
    n = max(1, len(names))
    off, on_, off2 = (statistics.median(times[a] + times[b]) for a, b in (("off", "off2"), ("on", "on2"), ("p1", "p4")))
    out(f"now {now.isoformat()} · session {siso} · in_window {bool(in_window)} · names {len(names)} · "
        f"repeats {BUILD_REPEATS} · resamples {RESAMPLES} · seed {SEED}")
    out(f"payload.build ms median: OFF {off:.1f} · ON {on_:.1f} · placebo OFF {off2:.1f}")

    def _bal(a, b, c, d):
        return [(x2 + x3) / 2 - (x1 + x4) / 2 for x1, x2, x3, x4 in zip(times[a], times[b], times[c], times[d])]

    _ci("added (ON − OFF, phase-balanced, paired)", _bal("off", "on", "on2", "off2"), out, per=n)
    _ci("placebo (OFF − OFF, same four slots)", _bal("p1", "p2", "p3", "p4"), out, per=n)
    m, lo, hi = boot_median_ci(find_ms)
    out(f"the new find's own ms: median {m:.1f} · 95% interval [{lo:.1f}, {hi:.1f}]")
    out(f"reads finds per GET: OFF {finds['off']} · ON {finds['on']} · OFF2 {finds['off2']} "
        f"(added {finds['on'] - finds['off']:+d})")
    for k, v in coverage(bodies["on"], docs, now, bool(in_window)).items():
        out(f"coverage · {k}: {v}")
    paths = sorted({generic_path(p) for p in diff_paths(bodies["off"], bodies["on"])})
    out("ON/OFF diff paths (live body, generic): " + (", ".join(paths) or "none"))
    return 0


# ── main ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _real_db():
    from chart_maps.gajjala_watch import colls as CO
    db = CO._db()
    if db is None:
        raise SystemExit("no database")
    return db


def main(argv=None, *, db=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.watch_gg_entry_probe_2026_12_02", description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--measure", action="store_true")
    g.add_argument("--fixture", action="store_true")
    ap.add_argument("--write", action="store_true", help="with --fixture: write the golden the FE + BE tests read")
    ap.add_argument("--out", default=str(OUT), help="with --fixture --write: the output path")
    args = ap.parse_args(argv)
    if args.fixture:
        on, off = fixture_payload(True), fixture_payload(False)
        bad = fixture_check(on)
        for r in on["rows"]:
            b = r.get("gg_entry") or {}
            print(r["symbol"], "·", b.get("state"), "·", b.get("tone"), "·", b.get("text"))
        print("ON/OFF diff paths:", *sorted({generic_path(p) for p in diff_paths(off, on)}), sep="\n  ")
        if bad:
            print("FIXTURE PROBLEMS:", *bad, sep="\n  ")
            return 1
        if args.write:
            Path(args.out).write_text(json.dumps(on, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
                                      encoding="utf-8")
            print("wrote", args.out)
        return 0
    db = db if db is not None else _real_db()
    return measure(db, now or datetime.now(ET))


if __name__ == "__main__":
    sys.exit(main())
