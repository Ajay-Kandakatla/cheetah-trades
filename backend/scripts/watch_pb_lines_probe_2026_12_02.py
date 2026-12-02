"""📍 Pullback lines under "now" on 👀 Watch, ⤢ and 🚩 cards — the cost + census probe and the 👀 FE fixture
(spec pblines rev 5 §4.7 `be-probe`, 2026-12-02).

Ajay 2026-12-02 ~11:35 ET, verbatim: "Can you add a new logic to add good potential entry lines on these watch lists..
Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"

🔴 Outside Gajjala's playbook. Display only. UNMEASURED: every number here is the COST of the build or a DESCRIPTIVE
count of what it draws, never a claim about an entry.

  python -m scripts.watch_pb_lines_probe_2026_12_02 --measure [--now ISO]
      READ-ONLY (every write method of both store wrappers raises). Run it ONLY in a THROWAWAY container
      (`verify-pblines`, --cpus 2), never in cheetah-market-app-api-1. Bars come from the 1-minute day CACHE only
      (VPP.cache_load: no provider, no write). Four measures, each in the arm order off, on, on, off plus an all-off
      placebo in the same four slots, GP.BUILD_REPEATS repeats, the balanced difference per repeat
      ((on1 + on2) − (off1 + off2)) / 2, the median and a 95% bootstrap interval through GP.boot_median_ci:
        M1 👀 cron build per name   — BLD.tile_update(…, "loaded") vs the same with pb=True
        M2 🚩 pass per name         — RUN._pb_lines_into({}, fr, sym, {}) with PBL.ON False vs True
        M3 👀 GET                   — PL.build with PBL.ON False vs True over a read-only db carrying M1's blocks
        M4 🚩 GET                   — GT.build with PBL.ON False vs True on the 3 busiest setup subs + 🧠, over a
                                      read-only store whose read docs carry M2's blocks
      then the census of each surface (the module's own functions; every flipped constant restored in a finally).
      Each name is read on the board session when it and its previous market day are cached, else on a SUBSTITUTE
      pair (VPP.pairs_for — the live session is never in the day cache while it runs) at VPP.midnight_after(that
      day). Exits 2 (VPP.EXIT_SHORT) on short coverage: no names, or a name with no cached pair.
  python -m scripts.watch_pb_lines_probe_2026_12_02 --measure --allow-missing [--now ISO]
      the same, but a name with no cached pair is LEFT OUT and listed on a `PARTIAL` line instead of exiting 2 (refix
      2026-12-02: the 15:20 ET run exited 2 on 3 👀 / 5 🚩 uncached names). Still exits 2 when no name is covered on a
      surface. Default OFF: the spec's exit-2 rule is unchanged.
  python -m scripts.watch_pb_lines_probe_2026_12_02 --fixture
      the 👀 fixture (hermetic: no Mongo, no network) through the REAL builders: GG's seven fixture names + one AMD
      name, tile docs via the REAL BLD.tile_update(…, pb=True), the REAL PL.build. Writes the FE JSON only when
      PB_FIXTURE_WRITE=1 (else compares and reports). The 🚩 fixture lives in the test file (it needs the pass
      scaffolding of tests/test_gajjala_run.py).

The probe reaches 🎯 GG only through `scripts.watch_gg_entry_probe_2026_12_02` (GP); it never names GG's module path.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import os
import statistics
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import watch_gg_entry_probe_2026_12_02 as GP
from scripts import watch_vprofile_probe_2026_11_29 as VPP

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[2]
WATCH_OUT = ROOT / "frontend" / "src" / "components" / "__fixtures__" / "gajjala_watch_pb_lines_2026_12_02.json"
CARDS_OUT = ROOT / "frontend" / "src" / "components" / "__fixtures__" / "gajjala_cards_pb_lines_2026_12_02.json"
GG_GOLDEN = ROOT / "frontend" / "src" / "lib" / "__fixtures__" / "ggwGgEntry.golden.json"
WRITE_ENV = "PB_FIXTURE_WRITE"        # "1" → the fixtures are WRITTEN; anything else → compared only
FIXTURE_SESSION = GP.FIXTURE_SESSION
FIXTURE_NOW = GP.FIXTURE_NOW
AMD_SYM = "AMDL"                      # MINE — the fixture's AMD name (synthetic minutes from 04:00; no stored 🚩 read)
FVG_NAMES = ("STEM", "SRTM", "TWOP", "INVD")     # spec §1.9: the GG fixture names that carry an FVG line
NONE_NAMES = ("KFLY", "OMH", "NORD")             # spec §1.9: the GG fixture names that carry none
SUBS_BUSIEST = 3                      # spec §4.7 M4: the 3 busiest setup subs (+ 🧠)
ARMS = (("off1", False), ("on1", True), ("on2", True), ("off2", False))
PLACEBO = (("p1", False), ("p2", False), ("p3", False), ("p4", False))


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _strict(obj) -> dict:
    """JSON round trip, allow_nan=False (a NaN / Infinity raises)."""
    return json.loads(json.dumps(obj, default=str, allow_nan=False, ensure_ascii=False))


def sorted_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _q(xs, q):
    return VPP._q(xs, q)


def ms_stats(xs) -> str:
    xs = [float(x) for x in xs]
    if not xs:
        return "n 0"
    return f"n {len(xs)} · median {statistics.median(xs):.3f} · p90 {_q(xs, 0.9):.3f} · max {max(xs):.3f} ms"


def balanced(t: dict, a: str, b: str, c: str, d: str) -> list:
    """Per repeat: ((b + c) − (a + d)) / 2 — slots 2 and 3 against slots 1 and 4."""
    return [((x2 + x3) - (x1 + x4)) / 2 for x1, x2, x3, x4 in zip(t[a], t[b], t[c], t[d])]


def ci_line(label: str, added: list, placebo: list, out, per=None) -> dict:
    """The added and the placebo medians with their 95% intervals, and the non-overlap read."""
    m, lo, hi = GP.boot_median_ci(added)
    pm, plo, phi = GP.boot_median_ci(placebo)
    sep = None if None in (lo, hi, plo, phi) else bool(lo > phi or hi < plo)
    tail = f" · per name {m / per:+.3f} ms" if per and m is not None else ""
    out(f"{label}: added median {m:+.3f} ms [95% {lo:+.3f}, {hi:+.3f}]{tail} · placebo median {pm:+.3f} ms "
        f"[95% {plo:+.3f}, {phi:+.3f}] · separable from the placebo: {'yes' if sep else 'no'}")
    return {"median": m, "lo": lo, "hi": hi, "placebo": (pm, plo, phi), "separable": sep}


@contextmanager
def flipped(mod, **vals):
    """Set module constants for the block; ALWAYS restored (also after a raise)."""
    saved = {k: getattr(mod, k) for k in vals}
    try:
        for k, v in vals.items():
            setattr(mod, k, v)
        yield
    finally:
        for k, v in saved.items():
            setattr(mod, k, v)


# ── the read-only, injecting wrappers (measure) ───────────────────────────────────────────────────────────────────
WRITES = GP.WRITES


class _Cur(list):
    """A list that answers the cursor calls a reader may chain (sort / limit / skip)."""

    def sort(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def skip(self, *a, **k):
        return self


class InjectReadsColl:
    """Reads pass through; every write method raises. `inject` = {SYM: block}: each found doc whose `symbol` is a key
    gets doc[key] = that block (the live read docs hold none before the deploy)."""

    def __init__(self, coll, inject=None, key=None):
        self._c, self._inject, self._key = coll, inject, key

    def __getattr__(self, attr):
        if attr in WRITES:
            def refuse(*a, **k):
                raise RuntimeError(f"probe is read-only: {attr} refused")
            return refuse
        return getattr(self._c, attr)

    def _put(self, d):
        if self._inject is None or not isinstance(d, dict):
            return d
        blk = self._inject.get(str(d.get("symbol") or "").upper())
        if blk is None:
            return d
        d = dict(d)
        d[self._key] = copy.deepcopy(blk)
        return d

    def find(self, *a, **k):
        return _Cur(self._put(d) for d in self._c.find(*a, **k))

    def find_one(self, *a, **k):
        return self._put(self._c.find_one(*a, **k))


def reads_store(inject=None, key=None):
    """The REAL GG5 store behind read-only wrappers; its READS docs carry `inject`."""
    from chart_maps.gajjala import store as GST
    real = {n: GST._coll(n) for n in GST.ALL}
    return GST.GajjalaStore({n: InjectReadsColl(c, inject if n == GST.READS else None, key)
                             for n, c in real.items() if c is not None})


# ── frames (the 1-minute day cache only) ──────────────────────────────────────────────────────────────────────────
def coverage(names, session) -> tuple:
    """({sym: (kind, d1, d2)}, missing names) through VPP.pairs_for: `real` = the board session and its previous market
    day are both in the 1-minute day cache; `substitute` = the newest cached pair before it (VPP's own rule, at most
    VPP.MEASURE_LOOKBACK_DAYS back — the live session is never in the day cache while it runs); else missing."""
    pairs = VPP.pairs_for(list(names), session, VPP.cached_day)
    return pairs, [s for s, p in pairs.items() if p[0] == "missing"]


def frames_by_day(pairs: dict, build) -> dict:
    """{sym: (Frames, day, clock)} — each name on its pair's day d2, the clock VPP.midnight_after(d2) (the vprofile
    probe's own clock for a cached day: every bar of that day closed). `build(syms, d2, clock)` = the surface's path."""
    groups: dict = {}
    for sym, (kind, _d1, d2) in pairs.items():
        if kind != "missing":
            groups.setdefault(d2, []).append(sym)
    out = {}
    for d2, syms in sorted(groups.items()):
        clock = VPP.midnight_after(d2)
        frs = build(syms, d2, clock)
        for sym in syms:
            if frs.get(sym) is not None:
                out[sym] = (frs[sym], d2, clock)
    return out


def gg5_frames(names, session, now) -> dict:
    """The 🚩 pass's OWN frames path (bars.frames_for with the pass's rules = the variant default) over the cache."""
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala import constants as GC
    return B.frames_for(list(names), session, now, load_day=VPP.cache_load, budget_sec=GC.PASS_BUDGET_SEC)


def watch_frames(names, session, now) -> dict:
    """The 👀 Watch's OWN frames path (build.frames → rules = C.FRAMES) over the cache."""
    return VPP.frames_of(names, session, now, VPP.cache_load)


# ── census (descriptive; the module's own functions) ──────────────────────────────────────────────────────────────
def census(frames: dict, *, watch: bool) -> dict:
    """What the module draws on these frames, counted. `watch` = the 👀 surface (a 1-min floor exists)."""
    from chart_maps.gajjala_watch import pb_lines as PBL
    S, A = PBL.structure, PBL.amd_sessions
    c = {"names": 0, "no engine bars": 0, "pulled back": {r: 0 for r in PBL.PULLBACK_RULES},
         "gaps by status": {}, "dropped by time hole": 0, "dropped by grid collapse": 0,
         "FVG lines by gap_status": {}, "dropped (stop traded on 1-min since)": {"fvg": 0, "amd": 0},
         "AMD low sweeps in distribution": {"kept": 0, "dropped (stop traded)": 0, "dropped (other)": 0},
         "cards by lines": {}, "blocks": {}}
    for sym, fr in frames.items():
        c["names"] += 1
        F = fr.frame(PBL.ENGINE_FRAME)
        df = PBL.engine_df(F)
        ref = PBL.ref_of(fr)
        blk = PBL.tile_block(fr)
        c["blocks"][sym] = blk
        kinds = tuple(sorted(ln["kind"] for ln in (blk or {}).get("lines") or []))
        key = f"{len(kinds)} · {'+'.join(kinds) or 'none'}"
        c["cards by lines"][key] = c["cards by lines"].get(key, 0) + 1
        for ln in (blk or {}).get("lines") or []:
            if ln["kind"] == "fvg":
                c["FVG lines by gap_status"][ln["gap_status"]] = c["FVG lines by gap_status"].get(ln["gap_status"], 0) + 1
        if df is None or ref is None:
            c["no engine bars"] += 1
            continue
        for rule in PBL.PULLBACK_RULES:
            if PBL.pulled_back(df, F, ref[0], rule=rule) is True:
                c["pulled back"][rule] += 1
        gaps = S.fvg_state(S.fair_value_gaps_raw(df), df)
        for g in gaps:
            if g.get("kind") == "bullish":
                c["gaps by status"][g["status"]] = c["gaps by status"].get(g["status"], 0) + 1
        if PBL.pulled_back(df, F, ref[0]) is not True:
            continue
        floor = PBL.floor_since(fr, F) if watch else None
        with flipped(PBL, FVG_SKIP_TIME_HOLES=False):
            loose = PBL.fvg_candidate(df, PBL.ENGINE_FRAME, ref[0], None)
        strict = PBL.fvg_candidate(df, PBL.ENGINE_FRAME, ref[0], None)
        if loose is not None and (strict is None or strict["price"] != loose["price"]):
            c["dropped by time hole"] += 1
        for cand in (strict, PBL.amd_candidate(df, PBL.ENGINE_FRAME, ref[0], None)):
            if isinstance(cand, dict) and (PBL._px(cand["price"]) == PBL._px(cand["stop"])
                                           or PBL._px(cand["price"]) == PBL._px(ref[0])):
                c["dropped by grid collapse"] += 1
        if watch and floor is not None:
            for kind in ("fvg", "amd"):
                fn = PBL.fvg_candidate if kind == "fvg" else PBL.amd_candidate
                before, after = fn(df, PBL.ENGINE_FRAME, ref[0], None), fn(df, PBL.ENGINE_FRAME, ref[0], floor)
                if before is not None and (after is None or after["price"] != before["price"]):
                    c["dropped (stop traded on 1-min since)"][kind] += 1
        cyc = A.session_cycle(PBL.start_indexed(df, PBL.ENGINE_FRAME), day=None)
        man = cyc.get("manipulation") if isinstance(cyc, dict) else None
        if isinstance(cyc, dict) and cyc.get("phase") == "distribution" and isinstance(man, dict) \
                and man.get("side") == "low":
            got = PBL.amd_candidate(df, PBL.ENGINE_FRAME, ref[0], floor)
            if got is not None:
                c["AMD low sweeps in distribution"]["kept"] += 1
            else:
                stop = man.get("price")
                sdf = PBL.start_indexed(df, PBL.ENGINE_FRAME)
                et = A._et(sdf)
                traded = (floor is not None and stop is not None and floor <= stop) or (
                    et is not None and stop is not None
                    and any(t.time() >= A.MANIPULATION_WINDOW[1] and lo <= stop
                            for t, lo in zip(et, sdf["low"].to_numpy())))
                c["AMD low sweeps in distribution"]["dropped (stop traded)" if traded else "dropped (other)"] += 1
    return c


def gg_overlap(body: dict) -> tuple:
    """(rows where a 📍 price prints the same broker price as a 🎯 GG line on the same card, rows with a 📍 line)."""
    from chart_maps.gajjala_watch import pb_lines as PBL
    hit = n = 0
    for r in body.get("rows") or []:
        lines = [ln for f in r.get("frames") or [] for ln in (f.get("tile") or {}).get("lines") or []]
        pb = {PBL._px(ln["price"]) for ln in lines if ln.get("src") == PBL.SRC}
        gg = {PBL._px(ln["price"]) for ln in lines if ln.get("src") == "gg" and isinstance(ln.get("price"), (int, float))}
        if pb:
            n += 1
            hit += 1 if pb & gg else 0
    return hit, n


def print_census(title: str, c: dict, out) -> None:
    out(f"census · {title} · names {c['names']} · no engine bars {c['no engine bars']}")
    for k in ("pulled back", "gaps by status", "FVG lines by gap_status", "dropped (stop traded on 1-min since)",
              "AMD low sweeps in distribution", "cards by lines"):
        out(f"  {k}: {json.dumps(c[k], sort_keys=True, ensure_ascii=False)}")
    out(f"  dropped by time hole: {c['dropped by time hole']} · dropped by grid collapse: "
        f"{c['dropped by grid collapse']}")


# ── --measure ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _timed_arms(fn, n_rep: int) -> dict:
    """{arm: [ms per repeat]} — fn(on) is timed in the slots off, on, on, off then p1..p4 (all off), interleaved."""
    t = {a: [] for a, _o in ARMS + PLACEBO}
    for _ in range(n_rep):
        for arm, on in ARMS + PLACEBO:
            t0 = time.perf_counter()
            fn(on)
            t[arm].append((time.perf_counter() - t0) * 1000)
    return t


def measure(db, now, *, out=print, store=None, allow_missing: bool = False) -> int:
    had_tab = "chart_maps.gajjala.tab" in sys.modules
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import run as RUN
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import pb_lines as PBL
    from chart_maps.gajjala_watch import payload as PL
    n_rep = GP.BUILD_REPEATS
    out(f"as-of clock {now.isoformat()} · repeats {n_rep} · resamples {GP.RESAMPLES} · seed {GP.SEED} · "
        f"chart_maps.gajjala.tab in sys.modules before the first _px: {had_tab}")
    session, w_names = VPP.board_names(db, now)
    _s, is_today, in_window = PL._session_of(now)
    st0 = store if store is not None else reads_store()
    g_docs = st0.reads(session)
    g_names = sorted({str(d.get("symbol") or "").upper() for d in g_docs if d.get("symbol")})
    w_pairs, w_miss = coverage(w_names, session)
    g_pairs, g_miss = coverage(g_names, session)

    def kinds(pairs):
        ks = [k for k, _a, _b in pairs.values()]
        return f"real {ks.count('real')} · substitute {ks.count('substitute')} · missing {ks.count('missing')}"
    out(f"session {session} · is_today {bool(is_today)} · in_window {bool(in_window)} · 👀 names {len(w_names)} "
        f"({kinds(w_pairs)}) · 🚩 names {len(g_names)} ({kinds(g_pairs)})")
    if not w_names or not g_names or ((w_miss or g_miss) and not allow_missing) \
            or len(w_miss) == len(w_names) or len(g_miss) == len(g_names):
        out(f"SHORT: no result recorded · 👀 missing {w_miss} · 🚩 missing {g_miss}")
        return VPP.EXIT_SHORT
    if w_miss or g_miss:
        w_pairs = {s: p for s, p in w_pairs.items() if s not in w_miss}
        g_pairs = {s: p for s, p in g_pairs.items() if s not in g_miss}
        out(f"PARTIAL (--allow-missing): measured 👀 {len(w_pairs)} of {len(w_names)} · 🚩 {len(g_pairs)} of "
            f"{len(g_names)} · NOT measured (no cached day pair) 👀 {w_miss} · 🚩 {g_miss}")
    wfd = frames_by_day(w_pairs, watch_frames)
    gfd = frames_by_day(g_pairs, gg5_frames)
    wf = {s: v[0] for s, v in wfd.items()}
    gf = {s: v[0] for s, v in gfd.items()}
    days = sorted({str(v[1]) for v in list(wfd.values()) + list(gfd.values())})
    out(f"frames built · 👀 {len(wf)} of {len(w_names)} · 🚩 {len(gf)} of {len(g_names)} · bar days {days} · each "
        f"name read at VPP.midnight_after(its day)")
    if not wf or not gf:
        out("SHORT: no frames built — no result recorded")
        return VPP.EXIT_SHORT
    saved_on = PBL.ON
    try:
        # M1 — 👀 cron build per name
        per1 = {s: {a: [] for a, _o in ARMS + PLACEBO} for s in wf}
        tot1 = {a: [] for a, _o in ARMS + PLACEBO}
        for _ in range(n_rep):
            for arm, on in ARMS + PLACEBO:
                tsum = 0.0
                for s, (fr, d2, clock) in wfd.items():
                    t0 = time.perf_counter()
                    BLD.tile_update(s, fr, d2, clock, "loaded", pb=on)
                    ms = (time.perf_counter() - t0) * 1000
                    per1[s][arm].append(ms)
                    tsum += ms
                tot1[arm].append(tsum)
        blk_ms, blocks1 = [], {}
        for s, fr in wf.items():
            t0 = time.perf_counter()
            blocks1[s] = PBL.tile_block(fr)
            blk_ms.append((time.perf_counter() - t0) * 1000)
        out("M1 👀 cron build (BLD.tile_update loaded, pb=False vs pb=True)")
        m1 = ci_line("  per loop (sum over names)", balanced(tot1, *[a for a, _o in ARMS]),
                     balanced(tot1, *[a for a, _o in PLACEBO]), out, per=len(wf))
        per_name_added = [statistics.median(balanced(per1[s], *[a for a, _o in ARMS])) for s in wf]
        out(f"  added per name (median over repeats) {ms_stats(per_name_added)}")
        out(f"  PBL.tile_block alone per name {ms_stats(blk_ms)} · sum {sum(blk_ms):.1f} ms vs "
            f"GG1M_MINUTE_BUDGET_SEC {GC.GG1M_MINUTE_BUDGET_SEC} s")
        out(f"  added per loop {m1['median']:+.1f} ms vs GG1M_MINUTE_BUDGET_SEC {GC.GG1M_MINUTE_BUDGET_SEC} s")

        # M2 — 🚩 pass per name
        per2 = {s: {a: [] for a, _o in ARMS + PLACEBO} for s in gf}
        tot2 = {a: [] for a, _o in ARMS + PLACEBO}
        for _ in range(n_rep):
            for arm, on in ARMS + PLACEBO:
                PBL.ON = on
                tsum = 0.0
                for s, fr in gf.items():
                    t0 = time.perf_counter()
                    RUN._pb_lines_into({}, fr, s, {})
                    ms = (time.perf_counter() - t0) * 1000
                    per2[s][arm].append(ms)
                    tsum += ms
                tot2[arm].append(tsum)
        PBL.ON = True
        blocks2 = {}
        for s, fr in gf.items():
            d: dict = {}
            RUN._pb_lines_into(d, fr, s, {})
            if PBL.TILE_KEY in d:
                blocks2[s] = d[PBL.TILE_KEY]
        out("M2 🚩 pass (RUN._pb_lines_into, PBL.ON False vs True)")
        m2 = ci_line("  per pass (sum over names)", balanced(tot2, *[a for a, _o in ARMS]),
                     balanced(tot2, *[a for a, _o in PLACEBO]), out, per=len(gf))
        per2_added = [statistics.median(balanced(per2[s], *[a for a, _o in ARMS])) for s in gf]
        out(f"  added per name (median over repeats) {ms_stats(per2_added)}")
        out(f"  added per pass {m2['median']:+.1f} ms vs PASS_BUDGET_SEC {GC.PASS_BUDGET_SEC} s")

        # M3 — 👀 GET
        wrapped = VPP.ReadOnlyDb(db, C.COLL_TILES, {s: b for s, b in blocks1.items()}, PBL.TILE_KEY)
        counts: dict = {}
        gst = GP._reads_store(counts)
        with GP.patched(gst, on=True, fixture=False):
            def get3(on):
                PBL.ON = on
                return PL.build(now, db=wrapped)
            bodies3 = {}
            for on in (False, True):
                bodies3[on] = _strict(get3(on))
                PBL.ON = on
                bodies3[f"bytes{on}"] = VPP._body_bytes(now, wrapped, PL.build)
            t3 = _timed_arms(get3, n_rep)
        PBL.ON = True
        out("M3 👀 GET (PL.build, PBL.ON False vs True, read-only db carrying M1's blocks)")
        ci_line("  per GET", balanced(t3, *[a for a, _o in ARMS]), balanced(t3, *[a for a, _o in PLACEBO]), out)
        for on in (False, True):
            raw, gz = bodies3[f"bytes{on}"]
            out(f"  {'ON ' if on else 'OFF'} bytes raw {len(raw):,} · gzip {len(gz):,}")
        out(f"  body Δ raw {len(bodies3['bytesTrue'][0]) - len(bodies3['bytesFalse'][0]):+,} · gzip "
            f"{len(bodies3['bytesTrue'][1]) - len(bodies3['bytesFalse'][1]):+,} · allow_nan OK (both bodies)")
        rows_on = [r for r in bodies3[True].get("rows") or [] if isinstance(r, dict)]
        n_pb = sum(1 for r in rows_on if PBL.TILE_KEY in r)
        hit, n_ov = gg_overlap(bodies3[True])
        out(f"  👀 cards with ≥1 📍 line (his ON default): {n_pb} / {len(rows_on)} · info.pb_text served: "
            f"{PBL.BOARD_TEXT_KEY in (bodies3[True].get('info') or {})} · pass.stale "
            f"{(bodies3[True].get('pass') or {}).get('stale')}")
        out(f"  👀 cards where a 📍 price prints on a 🎯 GG line: {hit} / {n_ov}")
        paths = sorted({GP.generic_path(p) for p in GP.diff_paths(bodies3[False], bodies3[True])})
        out("  ON/OFF diff paths (live body, generic): " + (", ".join(paths) or "none"))

        # M4 — 🚩 GET
        busy: dict = {}
        for d in g_docs:
            for k in (d.get("setups") or {}):
                busy[k] = busy.get(k, 0) + 1
        subs = [k for k, _n in sorted(busy.items(), key=lambda kv: (-kv[1], kv[0]))][:SUBS_BUSIEST]
        subs.append(GC.POTENTIAL_SUB)
        st4 = reads_store(blocks2, PBL.TILE_KEY)
        out(f"M4 🚩 GET (GT.build, PBL.ON False vs True; subs {subs}; read docs carry M2's blocks)")
        for sub in subs:
            def get4(on, sub=sub):
                PBL.ON = on
                return GT.build(sub, now=now, store=st4)
            b_off, b_on = _strict(get4(False)), _strict(get4(True))
            PBL.ON = True
            t4 = _timed_arms(get4, n_rep)
            PBL.ON = True
            ci_line(f"  {sub} per GET", balanced(t4, *[a for a, _o in ARMS]), balanced(t4, *[a for a, _o in PLACEBO]),
                    out)
            z = [len(gzip.compress(json.dumps(b, allow_nan=False).encode())) for b in (b_off, b_on)]
            tiles = [t for t in b_on.get("tiles") or [] if isinstance(t, dict) and t.get("bars")]
            n_blk = sum(1 for t in tiles if PBL.TILE_KEY in t)
            out(f"  {sub}: gzip OFF {z[0]:,} · ON {z[1]:,} · Δ {z[1] - z[0]:+,} · allow_nan OK · cards with ≥1 📍 "
                f"line {n_blk} / {len(tiles)} · pb_toggle served {PBL.BOARD_TOGGLE_KEY in b_on}")
    finally:
        PBL.ON = saved_on

    print_census("👀 Watch (1-min now, 1-min floor)", census(wf, watch=True), out)
    print_census("🚩 cards (5-min now, no 1-min frame)", census(gf, watch=False), out)
    out(f"precedents: 📊 4.10 ms per name and +14.2 ms per GET; 🎯 GG +3.0 / +3.5 ms per GET")
    return 0


# ── --fixture: the 👀 FE fixture ──────────────────────────────────────────────────────────────────────────────────
def amd_minutes(d: date):
    """Deterministic 1-minute bars 04:00 → 11:45 ET (UTC-naive index, the loader's session tags) for the AMD name: a
    flat 04:00–08:00 range (low 2.95), a sweep to 2.80 at 08:30 that closes back above, a 09:45 → 10:45 climb to 3.60,
    then a pullback to 3.30 that never trades the sweep low again; the last FIXTURE_FLAT_MIN minutes sit on 3.30."""
    import pandas as pd
    spec = []

    def put(h, m, o, hi, lo, c):
        spec.append((h, m, o, hi, lo, c))

    for k in range(240):                                       # 04:00–07:59, range 2.95–3.05
        m = 4 * 60 + k
        put(m // 60, m % 60, 3.00, 3.05, 2.95, 3.00)
    for k in range(30):                                        # 08:00–08:29
        m = 8 * 60 + k
        put(m // 60, m % 60, 3.00, 3.02, 2.98, 3.00)
    put(8, 30, 3.00, 3.00, 2.80, 2.85)                         # the sweep under the 04:00–08:00 low
    for k in range(74):                                        # 08:31–09:44, back above it
        m = 8 * 60 + 31 + k
        put(m // 60, m % 60, 3.02, 3.03, 3.01, 3.02)
    up = 60                                                    # 09:45–10:44: the climb to 3.60
    for k in range(up):
        m = 9 * 60 + 45 + k
        a = 3.02 + (3.60 - 3.02) * k / (up - 1)
        b = 3.02 + (3.60 - 3.02) * (k + 1) / (up - 1) if k + 1 < up else 3.60
        put(m // 60, m % 60, a, max(a, b) + 0.03, min(a, b) - 0.03, b)
    end = 11 * 60 + 45 - GP.FIXTURE_FLAT_MIN                   # 10:45 → the flat tail: the pullback to 3.30
    span = end - (10 * 60 + 45)
    for k in range(span):
        m = 10 * 60 + 45 + k
        a = 3.60 - (3.60 - 3.30) * k / span
        b = 3.60 - (3.60 - 3.30) * (k + 1) / span
        put(m // 60, m % 60, a, max(a, b) + 0.01, min(a, b) - 0.03, b)   # lower wicks: the 10:45 top stays the swing high
    for k in range(GP.FIXTURE_FLAT_MIN):
        m = end + k
        put(m // 60, m % 60, 3.30, 3.30, 3.30, 3.30)
    idx = [pd.Timestamp(datetime(d.year, d.month, d.day, h, m), tz=ET) for h, m, *_ in spec]
    rows = [{"open": o, "high": hi, "low": lo, "close": c, "volume": 4000.0 + (i * 37) % 1900,
             "session": "premarket" if h * 60 + m < 570 else "rth"}
            for i, (h, m, o, hi, lo, c) in enumerate(spec)]
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx).tz_convert("UTC").tz_localize(None))


def watch_fixture_dbs() -> tuple:
    """(Watch db, the 🚩 reads store): GG's seven names exactly as GG's golden builds them, but with the tile docs
    written through the REAL BLD.tile_update(…, pb=True), plus the AMD name; a fresh loop state doc."""
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala import store as GST
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    S, NOW = FIXTURE_SESSION, FIXTURE_NOW
    siso = S.isoformat()
    at = GP._at_utc(NOW, 60)
    tiles, reads = [], []
    names = GP.fixture_names() + [(AMD_SYM, None, None)]
    for i, (sym, setups, last) in enumerate(names):
        raw = amd_minutes(S) if sym == AMD_SYM else GP.synthetic_minutes(S, last, GP._levels(setups), i + 1)
        fr = B.build_frames(sym, S, NOW, None, raw, rules=C.FRAMES)
        if fr is None:
            raise SystemExit(f"fixture: no frames built for {sym}")
        _f, upd = BLD.tile_update(sym, fr, S, NOW, "loaded", pb=True)
        tiles.append({"_id": sym, **upd["$set"], "at": at, "loaded_at": at})
        if setups is not None:
            reads.append({"_id": GST.key(siso, sym), "date": siso, "symbol": sym, "at": at,
                          "setups": copy.deepcopy(setups)})
    syms = [s for s, _r, _l in names]
    added = {s: (at - timedelta(minutes=10 * (i + 1))).isoformat() + "+00:00" for i, s in enumerate(syms)}
    db = {C.COLL_LIST: GP.Coll([{"_id": C.LIST_DOC_ID, "symbols": syms, "added": added}]),
          C.COLL_TILES: GP.Coll(tiles), C.COLL_ALERTS: GP.Coll(),
          C.COLL_STATE: GP.Coll([{"_id": C.STATE_LATEST_ID, "at": GP._at_utc(NOW, 30), "n_names": len(syms),
                                  "n_read": len(syms)}])}
    st = GST.GajjalaStore({n: GP.Coll(reads if n == GST.READS else []) for n in GST.ALL})
    return db, st


def watch_fixture(*, pb_on: bool = True) -> dict:
    """The 👀 fixture body: the REAL PL.build over watch_fixture_dbs(), GG patched exactly as GG's golden is
    (GP.patched(st, on=True)), `pb_lines.ON` = pb_on; JSON round-tripped with allow_nan=False."""
    sys.dont_write_bytecode = True
    from chart_maps.gajjala_watch import pb_lines as PBL
    from chart_maps.gajjala_watch import payload as PL
    db, st = watch_fixture_dbs()
    with GP.patched(st, on=True), flipped(PBL, ON=bool(pb_on)):
        out = PL.build(FIXTURE_NOW, db=db)
    body = _strict(out)
    body["_meta"] = {"how": ("scripts/watch_pb_lines_probe_2026_12_02.watch_fixture: GG's seven fixture names "
                             "(watch_gg_entry_probe_2026_12_02) + the AMD name " + AMD_SYM + " on its own synthetic "
                             "minutes from 04:00; tile docs through the REAL build.tile_update(…, pb=True); the REAL "
                             "payload.build; GG patched as GG's golden is. Regenerate: PB_FIXTURE_WRITE=1 pytest "
                             "tests/test_watch_pb_lines_probe_2026_12_02.py"),
                     "session": FIXTURE_SESSION.isoformat(), "now": FIXTURE_NOW.isoformat()}
    return body


def watch_fixture_check(out: dict) -> list:
    from chart_maps.gajjala_watch import pb_lines as PBL
    bad = []
    if out.get("state") != "ok":
        bad.append(f"state {out.get('state')}")
    rows = {r["symbol"]: r for r in out.get("rows") or []}
    for s in FVG_NAMES:
        kinds = [r["kind"] for r in ((rows.get(s) or {}).get(PBL.TILE_KEY) or {}).get("rows") or []]
        if "fvg" not in kinds:
            bad.append(f"{s} carries no FVG line")
    for s in NONE_NAMES:
        if PBL.TILE_KEY in (rows.get(s) or {}):
            bad.append(f"{s} carries a {PBL.TILE_KEY} block")
    kinds = [r["kind"] for r in ((rows.get(AMD_SYM) or {}).get(PBL.TILE_KEY) or {}).get("rows") or []]
    if "amd" not in kinds:
        bad.append(f"{AMD_SYM} carries no AMD line")
    for k in (PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY):
        if k not in (out.get("info") or {}):
            bad.append(f"info.{k} missing")
    return bad


def write_or_compare(path: Path, body: dict) -> tuple:
    """(written, equal): writes `body` only when PB_FIXTURE_WRITE=1, else compares it with the file (sorted JSON)."""
    if os.environ.get(WRITE_ENV) == "1":
        path.write_text(json.dumps(body, ensure_ascii=False, indent=1, allow_nan=False) + "\n", encoding="utf-8")
        return True, True
    if not path.exists():
        return False, False
    return False, sorted_json(json.loads(path.read_text(encoding="utf-8"))) == sorted_json(body)


# ── main ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, *, db=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.watch_pb_lines_probe_2026_12_02", description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--measure", action="store_true")
    g.add_argument("--fixture", action="store_true")
    ap.add_argument("--now", default=None, help="with --measure: the as-of clock (ISO, ET when naive)")
    ap.add_argument("--allow-missing", action="store_true",
                    help="with --measure: leave out (and list) names with no cached day pair instead of exiting 2")
    args = ap.parse_args(argv)
    if args.fixture:
        body = watch_fixture()
        bad = watch_fixture_check(body)
        for r in body.get("rows") or []:
            print(r["symbol"], "·", [x["text"] for x in (r.get("pb_lines") or {}).get("rows") or []])
        written, equal = write_or_compare(WATCH_OUT, body)
        print("wrote" if written else ("equal to" if equal else "DIFFERS from"), WATCH_OUT)
        if bad:
            print("FIXTURE PROBLEMS:", *bad, sep="\n  ")
            return 1
        return 0 if equal else 1
    if now is None and args.now:
        now = datetime.fromisoformat(args.now)
        now = now if now.tzinfo else now.replace(tzinfo=ET)
    db = db if db is not None else GP._real_db()
    return measure(db, now or datetime.now(ET), allow_missing=bool(args.allow_missing))


if __name__ == "__main__":
    sys.exit(main())
