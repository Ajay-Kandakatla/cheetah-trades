"""📊 Gajjala's Watch volume profile — the measurement, the FE fixture and the (HIS CALL) seed (spec vprofile §4 `be` step 5).

Ajay, verbatim (2026-11-29): "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
day market open to current please? Like the one on Trading view".

READ-ONLY by default — nothing is written unless `--seed` (HIS CALL §7 #12, never run by an executor). Run it in a
THROWAWAY container (never inside cheetah-market-app-api-1), outside the pass window:

  python -m scripts.watch_vprofile_probe_2026_11_29 --measure
      the board session's tile docs (one read) → its names (n_board). Bars from the 1-minute day CACHE only (no provider,
      no write) through the Watch's own frames path `build.frames(…, load_day=cache_load)`. Per name the REAL pair
      (previous session, board session) when both are cached, else a SUBSTITUTE pair (the newest cached market day d2
      before the session whose previous market day is cached too, at most MEASURE_LOOKBACK_DAYS back), else missing.
      EXITS 2 with no latency / bytes result when n_real + n_substitute < n_board. Prints compute ms per name
      (median / p90 / max; real and substitute apart), `payload.build` ms OFF vs ON (median of BUILD_REPEATS) through a
      read-only db wrapper that injects the computed blocks, raw / gzip bytes via api `_body`, the allow_nan check.
  python -m scripts.watch_vprofile_probe_2026_11_29 --fixture [--write] [--out PATH]
      the FE fixture through the REAL `payload.build` over an in-memory store: AKAN and FTHM from REAL cached bars
      (session 2026-11-27, now 2026-11-27 17:00 ET) + a synthetic PREVMISS row (no previous day stored).
  python -m scripts.watch_vprofile_probe_2026_11_29 --seed [--cache-only]
      HIS CALL. `$set` of `vprofile` ONLY on the board session's tile docs. Bars via `load_intraday` NON-force (a missing
      completed day is fetched from Massive AND written to the 1-minute day cache — the loader's own write); with
      `--cache-only` the cache only (no provider, no day-cache write; a name without a cached session day is skipped).
      Refuses inside the pass window or while vprofile.VPROFILE_ON is False. A None block is never written.

Display only, UNMEASURED: the numbers are latency / bytes of the build, never a claim about the profile.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import statistics
import sys
import time
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")
MEASURE_LOOKBACK_DAYS = 10            # MINE — probe-only, never a rule: how far back a substitute pair is searched
BUILD_REPEATS = 20                    # MINE — probe-only: payload.build timings per arm
FIXTURE_SESSION = date(2026, 11, 27)
FIXTURE_NOW = datetime(2026, 11, 27, 17, 0, tzinfo=ET)
FIXTURE_REAL = ("AKAN", "FTHM")
FIXTURE_PREVMISS = "PREVMISS"
OUT = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__"
       / "gajjala_watch_vprofile_2026_11_29.json")
EXIT_SHORT = 2                        # n_real + n_substitute < n_board
EXIT_REFUSED = 3                      # the seed refused (in window / switch off)


# ── loaders (the frames path's `load_day` hook) ───────────────────────────────────────────────────────────────────
def cache_load(sym, day, force=False, **kw):
    """The 1-minute day CACHE only: no provider, no write. None when the day is not cached."""
    from daytrading import data as dt_data
    df = dt_data._mongo_get_day(sym, day)
    if df is None or df.empty:
        return None
    return dt_data._filter_sessions(df, True, True)


def make_seed_load(counts: dict):
    """`load_intraday` NON-force (drops bars.frames_for's force=True for today): a cached completed day is a cache hit;
    a missing one is fetched from Massive and WRITTEN to the day cache by the loader itself. Counts both."""
    from daytrading import data as dt_data
    counts.setdefault("provider_day_fetches", 0)
    counts.setdefault("day_cache_writes", 0)

    def seed_load(sym, day, force=False, **kw):
        hit = dt_data._mongo_get_day(sym, day)
        if hit is None or hit.empty:
            counts["provider_day_fetches"] += 1
        df = dt_data.load_intraday(sym, day, force=False, **kw)
        if (hit is None or hit.empty) and df is not None and len(df) and day != dt_data._today_et():
            counts["day_cache_writes"] += 1
        return df
    return seed_load


def cached_day(sym, day) -> bool:
    """Is the (Massive-spelled) name's day in the 1-minute day cache? Read-only."""
    from daytrading import data as dt_data
    from sepa.symbols import for_massive
    df = dt_data._mongo_get_day(for_massive(sym), day)
    return df is not None and not df.empty


def frames_of(names, session, now, load_day, per_name=None) -> dict:
    """THE Watch frames path (build.frames → bars.frames_for → bars.build_frames) with the given `load_day`."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala_watch import build as BLD
    return BLD.frames(list(names), session, now, load_day=load_day, budget_sec=GC.PASS_BUDGET_SEC, per_name=per_name)


def midnight_after(d: date) -> datetime:
    return datetime.combine(d + timedelta(days=1), dtime(0, 0), tzinfo=ET)


# ── pairs ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def pairs_for(names, session, get_day) -> dict:
    """{sym: ('real' | 'substitute' | 'missing', d1, d2)} — real = (prev_market_day(session), session) both cached;
    substitute = the newest market day d2 < session (≤ MEASURE_LOOKBACK_DAYS market days back) cached with its
    prev_market_day cached too; else missing (None, None)."""
    from catalysts.medical.reaction import prev_market_day
    s = session if isinstance(session, date) else date.fromisoformat(str(session)[:10])
    out = {}
    for sym in names:
        p = prev_market_day(s)
        if get_day(sym, s) and get_day(sym, p):
            out[sym] = ("real", p, s)
            continue
        d2, found = s, None
        for _ in range(MEASURE_LOOKBACK_DAYS):
            d2 = prev_market_day(d2)
            d1 = prev_market_day(d2)
            if get_day(sym, d2) and get_day(sym, d1):
                found = (d1, d2)
                break
        out[sym] = ("substitute", *found) if found else ("missing", None, None)
    return out


# ── the read-only db wrapper (measure) ────────────────────────────────────────────────────────────────────────────
class ReadOnlyColl:
    """Reads pass through; every write method raises. `inject` = {_id: block} put on each found doc's `vprofile`."""

    WRITES = ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
              "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "bulk_write", "create_index",
              "drop")

    def __init__(self, coll, inject=None, key="vprofile"):
        self._c, self._inject, self._key = coll, inject, key

    def __getattr__(self, name):
        if name in self.WRITES:
            def refuse(*a, **k):
                raise RuntimeError(f"probe is read-only: {name} refused")
            return refuse
        return getattr(self._c, name)

    def find(self, *a, **k):
        cur = self._c.find(*a, **k)
        if self._inject is None:
            return cur
        out = []
        for d in cur:
            if isinstance(d, dict):
                d = dict(d)
                d[self._key] = self._inject.get(d.get("_id"))
            out.append(d)
        return out

    def find_one(self, *a, **k):
        return self._c.find_one(*a, **k)


class ReadOnlyDb:
    def __init__(self, db, tiles_name, inject, key):
        self._db, self._tiles, self._inject, self._key = db, tiles_name, inject, key

    def __getitem__(self, name):
        return ReadOnlyColl(self._db[name], self._inject if name == self._tiles else None, self._key)

    def __getattr__(self, name):
        return self[name]


def _q(xs, q):
    s = sorted(xs)
    if not s:
        return None
    return s[min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))]


def _stats(xs) -> str:
    if not xs:
        return "n 0"
    return f"n {len(xs)} · median {statistics.median(xs):.2f} · p90 {_q(xs, 0.9):.2f} · max {max(xs):.2f}"


# ── --measure ─────────────────────────────────────────────────────────────────────────────────────────────────────
def board_names(db, now) -> tuple:
    """(session, [names]) — the board session's tile docs, ONE read."""
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    session, _is_today, _in_window = BLD.session_of(now)
    siso = session.isoformat()[:10]
    docs = list(db[C.COLL_TILES].find({"session": siso}, {"_id": 1}))
    return session, sorted({d["_id"] for d in docs if isinstance(d, dict) and isinstance(d.get("_id"), str)})


def measure(db, now, *, get_day=cached_day, load_day=cache_load, out=print) -> int:
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import payload as PL
    from chart_maps.gajjala_watch import vprofile as VP
    session, names = board_names(db, now)
    pairs = pairs_for(names, session, get_day)
    kinds = [k for k, _a, _b in pairs.values()]
    n_board, n_real, n_sub, n_miss = len(names), kinds.count("real"), kinds.count("substitute"), kinds.count("missing")
    out(f"session {session} · n_board {n_board} · n_real {n_real} · n_substitute {n_sub} · n_missing {n_miss}")
    if n_board == 0 or n_real + n_sub < n_board:
        out(f"SHORT: n_real + n_substitute = {n_real + n_sub} < n_board {n_board} — no result recorded "
            f"(missing: {', '.join(s for s, p in pairs.items() if p[0] == 'missing')})")
        return EXIT_SHORT
    groups: dict = {}
    for sym, (kind, d1, d2) in pairs.items():
        groups.setdefault(d2, []).append(sym)
    blocks, ms = {}, {"real": [], "substitute": []}
    no_frames = []
    for d2, syms in sorted(groups.items()):
        pnow = midnight_after(d2)
        frs = frames_of(syms, d2, pnow, load_day)
        for sym in syms:
            fr = frs.get(sym)
            if fr is None:
                no_frames.append(sym)
                continue
            t0 = time.perf_counter()
            blk = VP.compute(fr.raw, d2, pnow)
            ms[pairs[sym][0]].append((time.perf_counter() - t0) * 1000)
            blocks[sym] = blk
    out(f"compute ms (real) {_stats(ms['real'])}")
    out(f"compute ms (substitute) {_stats(ms['substitute'])}")
    out(f"no frames: {len(no_frames)} {no_frames} · None blocks: {sum(1 for b in blocks.values() if b is None)}")
    sizes = [len(json.dumps(b, allow_nan=False)) for b in blocks.values() if b is not None]
    out(f"stored block bytes {_stats([float(x) for x in sizes])}")
    wrapped = ReadOnlyDb(db, C.COLL_TILES, blocks, VP.TILE_KEY)
    arms = (("off", False), ("on", True))
    times, bodies = {a: [] for a, _on in arms}, {}
    real_build = PL.build
    saved = VP.VPROFILE_ON
    try:
        for arm, on in arms:                                   # one untimed warm-up per arm (imports, first reads)
            VP.VPROFILE_ON = on
            json.dumps(real_build(now, db=wrapped), allow_nan=False, default=str)
            bodies[arm] = _body_bytes(now, wrapped, real_build)
        for _ in range(BUILD_REPEATS):                         # the arms interleaved — no drift between them
            for arm, on in arms:
                VP.VPROFILE_ON = on
                t0 = time.perf_counter()
                real_build(now, db=wrapped)
                times[arm].append((time.perf_counter() - t0) * 1000)
    finally:
        VP.VPROFILE_ON = saved
    off, on = statistics.median(times["off"]), statistics.median(times["on"])
    out(f"payload.build ms median of {BUILD_REPEATS}: OFF {off:.1f} · ON {on:.1f} · added {on - off:+.1f}")
    for arm in ("off", "on"):
        raw, gz = bodies[arm]
        out(f"{arm.upper()} bytes raw {len(raw):,} · gzip {len(gz):,} · NaN in body {b'NaN' in raw}")
    out(f"added raw {len(bodies['on'][0]) - len(bodies['off'][0]):+,} · gzip "
        f"{len(bodies['on'][1]) - len(bodies['off'][1]):+,} · allow_nan OK")
    return 0


def _body_bytes(now, wrapped, real_build) -> tuple:
    """api `_body` (scrub → JSONResponse → gzip) over the wrapped db."""
    from chart_maps.gajjala_watch import api as API
    from chart_maps.gajjala_watch import payload as PL
    PL.build = lambda n, only=None, db=None: real_build(n, db=wrapped, only=only)
    try:
        return API._body(now, None)
    finally:
        PL.build = real_build


# ── --fixture ─────────────────────────────────────────────────────────────────────────────────────────────────────
class Coll:
    """The smallest in-memory collection `payload.build` needs (no network, no Mongo)."""

    def __init__(self, docs=None):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}

    @staticmethod
    def _match(d, q):
        for k, v in (q or {}).items():
            if isinstance(v, dict) and "$in" in v:
                if d.get(k) not in v["$in"]:
                    return False
            elif d.get(k) != v:
                return False
        return True

    def find(self, q=None, projection=None):
        return [copy.deepcopy(d) for d in self.docs.values() if self._match(d, q)]

    def find_one(self, q=None, projection=None):
        got = self.find(q)
        return got[0] if got else None

    def update_one(self, flt, upd, upsert=False):
        hit = [d for d in self.docs.values() if self._match(d, flt)]
        if not hit and not upsert:
            return
        d = hit[0] if hit else self.docs.setdefault(flt["_id"], {"_id": flt["_id"]})
        for k, v in upd.get("$set", {}).items():
            d[k] = copy.deepcopy(v)


def synthetic_minutes(d, center, amp, seed, start=(4, 0), end=(17, 0)):
    """Deterministic 1-minute bars [start, end) ET, UTC-naive index, the loader's session tags (PREVMISS only)."""
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *start), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *end), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    rows = []
    for i, ts in enumerate(idx):
        m = ts.hour * 60 + ts.minute
        p = center * (1 + amp * math.sin((i + seed) / 41.0) + amp * 0.3 * math.sin((i + seed) / 9.0))
        w = center * amp * 0.08
        rows.append({"open": p - w * 0.3, "high": p + w, "low": p - w, "close": p,
                     "volume": float(2000 + (i * 53) % 1700),
                     "session": "premarket" if m < 570 else ("rth" if m < 960 else "afterhours")})
    return pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))


def _sidecars_off():
    """The display-only sidecars that read OTHER stores → their documented fault values (deterministic fixture)."""
    from chart_maps.gajjala_watch import payload as PL

    def broker_off(out, state_doc, siso):
        for r in out.get("rows") or []:
            r["broker_text"] = None
        out["broker"] = None

    def sections_off(rows, *a, **k):
        for r in rows:
            r["org"] = None
        return rows, None
    PL.aplus_section = lambda names, siso, **k: {}
    PL._tags_section = lambda names, session, is_today: {}
    PL._float_section = lambda names, session, now, tags_by: {}
    PL._broker_section = broker_off
    PL._sections = sections_off
    PL.rules_section = lambda *a, **k: ({}, None, {}, None)
    PL.runners_section = lambda *a, **k: (None, {})


def fixture_db(load_day=cache_load) -> dict:
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    S, NOW = FIXTURE_SESSION, FIXTURE_NOW
    frs = frames_of(FIXTURE_REAL, S, NOW, load_day)
    missing = [s for s in FIXTURE_REAL if s not in frs]
    if missing:
        raise SystemExit(f"fixture: no cached frames for {missing} on {S} (both days must be in the 1-minute cache)")
    frs[FIXTURE_PREVMISS] = B.build_frames(FIXTURE_PREVMISS, S, NOW, None, synthetic_minutes(S, 3.2, 0.03, 5.0),
                                           rules=C.FRAMES)
    at = NOW.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    tiles = []
    syms = list(FIXTURE_REAL) + [FIXTURE_PREVMISS]
    for sym in syms:
        _f, upd = BLD.tile_update(sym, frs[sym], S, NOW, "loaded")
        tiles.append({"_id": sym, **upd["$set"], "at": at, "loaded_at": at})
    added = {s: (at - timedelta(minutes=10 * (i + 1))).isoformat() + "+00:00" for i, s in enumerate(syms)}
    return {C.COLL_LIST: Coll([{"_id": C.LIST_DOC_ID, "symbols": syms, "added": added}]),
            C.COLL_TILES: Coll(tiles), C.COLL_ALERTS: Coll(),
            C.COLL_STATE: Coll([{"_id": C.STATE_LATEST_ID, "at": at - timedelta(seconds=30), "n_names": len(syms),
                                 "n_read": len(syms)}])}


def fixture_payload(load_day=cache_load) -> dict:
    sys.dont_write_bytecode = True
    from chart_maps.gajjala_watch import payload as PL
    _sidecars_off()
    out = PL.build(FIXTURE_NOW, db=fixture_db(load_day))
    return json.loads(json.dumps(out, default=str, allow_nan=False))


def fixture_check(out: dict) -> list:
    from chart_maps.gajjala import si_poc as SP
    from chart_maps.gajjala_watch import vprofile as VP
    bad = []
    if out.get("state") != "ok":
        bad.append(f"state {out.get('state')}")
    if not (out.get("info") or {}).get("vprofile_text"):
        bad.append("info.vprofile_text missing")
    rows = {r["symbol"]: r for r in out.get("rows") or []}
    for sym in list(FIXTURE_REAL) + [FIXTURE_PREVMISS]:
        vp = (rows.get(sym) or {}).get("vprofile")
        if not isinstance(vp, dict) or not vp.get("rows"):
            bad.append(f"{sym} has no vprofile")
    akan = (rows.get("AKAN") or {}).get("vprofile") or {}
    tile5 = next((f["tile"] for f in (rows.get("AKAN") or {}).get("frames") or [] if f.get("tf") == "5m"), {})
    lows = [b["l"] for b in tile5.get("bars") or [] if isinstance(b.get("l"), (int, float))]
    if akan and lows and not any(r[1] < min(lows) and (r[2] + r[3]) > 0 for r in akan.get("rows") or []):
        bad.append("AKAN: no profile volume under its 5-min chart (the ▼ marker case)")
    fthm = (rows.get("FTHM") or {}).get("vprofile") or {}
    if fthm:
        edges = [r[0] for r in fthm.get("rows") or []]
        if fthm.get("px_dp") != SP.PX_DP:
            bad.append(f"FTHM px_dp {fthm.get('px_dp')} (sub-$1 → {SP.PX_DP})")
        if len(set(edges)) != len(edges):
            bad.append("FTHM rows are not distinct")
    pm = (rows.get(FIXTURE_PREVMISS) or {}).get("vprofile") or {}
    want = VP.PREV_MISSING_TEXT.format(prev=pm.get("prev_session"))
    if pm and (pm.get("prev_missing") is not True or want not in (pm.get("title") or "")):
        bad.append("PREVMISS does not carry the previous-session-missing words")
    if "NaN" in json.dumps(out):
        bad.append("NaN in the body")
    return bad


# ── --seed (HIS CALL) ─────────────────────────────────────────────────────────────────────────────────────────────
def seed(db, now, *, cache_only: bool, load_day=None, out=print) -> int:
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import vprofile as VP
    session, _is_today, in_window = BLD.session_of(now)
    if in_window:
        out("REFUSED: inside the pass window — seed only out of window")
        return EXIT_REFUSED
    if not VP.VPROFILE_ON:
        out("REFUSED: vprofile.VPROFILE_ON is False")
        return EXIT_REFUSED
    siso = session.isoformat()[:10]
    _s, names = board_names(db, now)
    counts = {"names": len(names), "seeded": 0, "skipped": 0, "no_frames": 0, "over_budget": 0, "none_block": 0}
    load = load_day or (cache_load if cache_only else make_seed_load(counts))
    per: dict = {}
    frs = frames_of(names, session, now, load, per_name=per)
    for sym in names:
        fr = frs.get(sym)
        if fr is None:
            counts["skipped"] += 1
            counts["over_budget" if (per.get(sym) or {}).get("status") == "over_budget" else "no_frames"] += 1
            continue
        blk = VP.tile_block(fr, session, now)
        if blk is None:
            counts["skipped"] += 1
            counts["none_block"] += 1
            continue
        db[C.COLL_TILES].update_one({"_id": sym, "session": siso}, {"$set": {VP.TILE_KEY: blk}})
        counts["seeded"] += 1
    counts.setdefault("provider_day_fetches", 0)
    counts.setdefault("day_cache_writes", 0)
    out(" · ".join(f"{k} {v}" for k, v in counts.items()))
    return 0


# ── main ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _real_db():
    from chart_maps.gajjala_watch import colls as CO
    db = CO._db()
    if db is None:
        raise SystemExit("no database")
    return db


def main(argv=None, *, db=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.watch_vprofile_probe_2026_11_29", description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--measure", action="store_true")
    g.add_argument("--fixture", action="store_true")
    g.add_argument("--seed", action="store_true", help="HIS CALL — writes `vprofile` on the board session's tile docs")
    ap.add_argument("--write", action="store_true", help="with --fixture: write the JSON the FE tests read")
    ap.add_argument("--out", default=str(OUT), help="with --fixture --write: the output path")
    ap.add_argument("--cache-only", action="store_true", help="with --seed: the day cache only (no provider)")
    args = ap.parse_args(argv)
    now = now or datetime.now(ET)
    if args.fixture:
        out = fixture_payload()
        bad = fixture_check(out)
        for r in out["rows"]:
            vp = r.get("vprofile") or {}
            print(r["symbol"], "rows", len(vp.get("rows") or []), "px_dp", vp.get("px_dp"), "poc", vp.get("poc"),
                  "prev_missing", vp.get("prev_missing"), vp.get("from_et"), "→", vp.get("to_et"))
        if bad:
            print("FIXTURE PROBLEMS:", *bad, sep="\n  ")
            return 1
        if args.write:
            Path(args.out).write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
            print("wrote", args.out)
        return 0
    db = db if db is not None else _real_db()
    if args.measure:
        return measure(db, now)
    return seed(db, now, cache_only=bool(args.cache_only))


if __name__ == "__main__":
    sys.exit(main())
