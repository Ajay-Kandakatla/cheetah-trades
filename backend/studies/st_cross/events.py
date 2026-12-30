"""Who is in, which bars are a signal, and the cut points (spec rev 2 §3.1-§3.5). NO outcome is computed in this file: every
number at session t reads bars <= t.

The engine decides the clean runs, the cohort, the crosses, the facts, the pullback and the arms. This file feeds it one
name at a time and keeps the answers in two tables:
  pool    one row per name-day in the cohort (the only possible trades, controls and placebo names), sorted by day, name
  crosses one row per 9×30 or 9×21 up-cross on a cohort day
"""
from __future__ import annotations

import gzip
import json
import math
from bisect import bisect_right
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np

from short_term_cross import engine as E
from short_term_cross import vendor as V

from . import const as K

FIELDS = ("o", "h", "l", "c", "v")
IN = 255                                                              # reason code of a name-day in the cohort
REASONS = ("type", "price", "dollar_volume", "short", E.SHELL)
YES, NO, UNKNOWN = 1, 0, -1


def flag(x) -> int:
    return UNKNOWN if x is None else int(bool(x))


# ── inputs ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _date(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


class Inputs:
    """The insider study's cache folder, read-only, plus groups.json."""

    def __init__(self, cache, groups_path):
        root = Path(cache)
        self.root = root
        self.symbols = json.loads((root / "panel" / "symbols.json").read_text())
        self.sessions = [date.fromisoformat(s) for s in json.loads((root / "panel" / "sessions.json").read_text())]
        self.iso = [d.isoformat() for d in self.sessions]
        self.ord = np.array([d.toordinal() for d in self.sessions], dtype=np.int64)
        self.panel = {f: np.load(root / "panel" / f"{f}.npy", mmap_mode="r") for f in FIELDS}
        self.splits = _gz(root / "massive" / "splits.json.gz").get("splits", {})
        self.groups = json.loads(Path(groups_path).read_text())
        self.list_dates, self.lists = [], []
        for p in sorted((root / "massive" / "types").glob("*.json.gz")):
            self.list_dates.append(date.fromisoformat(p.name[:10]))
            self.lists.append(_gz(p) or {})
        self.list_at = np.array([bisect_right(self.list_dates, d) - 1 for d in self.sessions])
        self.span0 = self.iso.index(K.SPAN_START)
        self.last = self.iso.index(K.LAST_ENTRY)
        self.split = self.iso.index(K.SPLIT_ENTRY)

    def type_at(self, sym, L):
        """The type on list L; a name missing there takes the next list's (the insider study's `TypeLists`)."""
        if L < 0:
            return None
        t = (self.lists[L].get(sym) or {}).get("type")
        if not t and L + 1 < len(self.lists):
            t = (self.lists[L + 1].get(sym) or {}).get("type")
        return t

    def ever_typed(self, sym) -> bool:
        return any((lst.get(sym) or {}).get("type") in K.TYPES for lst in self.lists)

    def sic(self, sym):
        p = self.root / "massive" / "sic" / f"{sym}.json"
        return json.loads(p.read_text()).get("sic") if p.exists() else None


def factors(splits, ord_) -> np.ndarray:
    """One number per session: a printed price × it = the price on the share basis of the panel's last session. Two days
    before the same later split carry the same extra factor, so every ratio at t is the same with or without it."""
    out = np.ones(ord_.size)
    for x in splits or []:
        ex, fr, to = _date(x.get("execution_date")), _num(x.get("split_from")), _num(x.get("split_to"))
        if ex is None or not fr or not to or fr < 0 or to < 0:
            continue
        out[:int(np.searchsorted(ord_, ex.toordinal()))] /= to / fr
    return out


def roll_mean(x, n) -> np.ndarray:
    out = np.full(x.size, np.nan)
    if x.size >= n:
        cs = np.concatenate([[0.0], np.cumsum(x)])
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def back_return(a, n) -> np.ndarray:
    """Percent return over n bars, the arithmetic of `vendor.trailing_return`."""
    out = np.full(a.size, np.nan)
    if a.size > n:
        out[n:] = (a[n:] / a[:-n] - 1.0) * 100.0
    return out


class Name:
    """One name: printed bars only (a finite positive close), on one split basis, cut into the engine's clean runs."""

    def __init__(self, inp: Inputs, i: int):
        self.i, self.sym = i, inp.symbols[i]
        raw = {f: np.asarray(inp.panel[f][i], dtype=np.float64) for f in FIELDS}
        self.q = np.flatnonzero(np.isfinite(raw["c"]) & (raw["c"] > 0))
        fac = factors(inp.splits.get(self.sym), inp.ord)[self.q]
        self.px = raw["c"][self.q]
        self.o, self.h, self.l, self.c = (raw[f][self.q] * fac for f in ("o", "h", "l", "c"))
        vol = raw["v"][self.q]
        self.v = vol / fac                                            # shares on the same basis (spec §6: a split is no light volume)
        self.dollars = self.px * np.nan_to_num(vol)
        self.runs = E.clean_runs(self.q, self.c) if self.q.size else []


# ── the build ───────────────────────────────────────────────────────────────────────────────────────────────────────
class Book:
    """The tables. `names` = panel rows of the names that were ever CS or ADRC; `m` everywhere = a position in it."""


SLIM = ("pair", "both_rising", "all_rising", "spread_pct", "spread_state", "macd_state", "vs_qqq", "vs_industry")


def slim(f) -> dict:
    out = {k: f[k] for k in SLIM}
    out["slope"] = {E.CROSS_FAST: f["slope"][E.CROSS_FAST]}
    return out


def _minus(a, b):
    return None if a is None or b is None else a - b


def _cut(b, s, slow, a, z):
    """Bars and lines a..z (z exclusive) of one run. The pullback read never looks more than 50 bars back, so with a at
    least 60 bars before the cross the answer is the one of the whole run (tested)."""
    keys = (f"ema{E.CROSS_FAST}", f"ema{slow}", "sma50")
    return [x[a:z] for x in b], {"n": z - a, **{k: s[k][a:z] for k in keys}}


def loose_pullback(o, h, l, c, v, ef, u, z):                                                    # noqa: E741
    """Side row `pb_loose`, the rule of the spec's first revision: the FIRST bar that comes within 1% of the EMA9 and
    closes 0.5% under the high since the cross, its own high included; it counts only when that same bar is green, over the
    EMA9 and its 3-bar mean volume is under the 50 bars before those three."""
    high = np.maximum.accumulate(h[u:z])
    for k in range(u + 1, z):
        if l[k] <= ef[k] * (1 + V.EMA_TOUCH_PCT) and c[k] <= high[k - u] * (1 - V.MIN_PULLBACK_PCT / 100):
            light = v[k - 2:k + 1].mean() < v[k - 2 - V.AVG_VOL_WINDOW:k - 2].mean()
            return k if c[k] > o[k] and c[k] > ef[k] and light else None
    return None


def pullbacks(b, s, slow, u) -> dict:
    """{variant: (state, signal bar or None, touch bar or None)} for the cross at bar u of one run."""
    ef, es, n = s[f"ema{E.CROSS_FAST}"], s[f"ema{slow}"], s["n"]
    z = u + 1
    while z < n and ef[z] is not None and es[z] is not None and ef[z] > es[z]:
        z += 1
    z = min(n, z + 1)                                                 # one bar more, so the engine sees the cross go
    a = max(0, u - E.MIN_BARS)
    cb, cs = _cut(b, s, slow, a, z)
    out, up = {}, lambda i: None if i is None else i + a
    for name, need in K.PB_VARIANTS.items():
        r = E.first_pullback(*cb, cs, slow, u - a, z - a - 1, need=need)
        out[name] = (r["state"], up(r["i"]) if r["state"] == E.SIGNAL else None, up(r["touch_i"]))
    state, k, touch = out["pb"]
    first = (E.NONE_YET, None, None)
    if state == E.SIGNAL:
        dip = E.first_pullback(*cb, cs, slow, u - a, z - a - 1, need=("real_dip",))
        if dip["state"] == E.SIGNAL and k - (dip["i"] + a) < V.PULLBACK_LOOKBACK:
            first = (state, k, touch)
    out["pb_first_touch"] = first if state != E.UNKNOWN else (state, None, None)
    k = loose_pullback(*cb, cs[f"ema{E.CROSS_FAST}"], u - a, z - a)
    out["pb_loose"] = (E.SIGNAL if k is not None else E.NONE_YET, up(k), up(k))
    return out


def build(inp: Inputs, *, stride=None, log=lambda *_: None) -> Book:
    bk = Book()
    N = len(inp.sessions)
    t0, t1 = max(0, inp.span0 - 1), inp.last - 1                      # signal sessions: the entry is the next open
    fun = Counter()
    keep = []
    for i, s in enumerate(inp.symbols):
        if inp.ever_typed(s):
            if inp.groups.get(s) == E.SHELL:
                fun["names_shell"] += 1
            else:
                keep.append(i)
    if stride:
        keep = keep[(len(keep) - 1) % stride::stride]
    M = len(keep)
    bk.names = np.array(keep, dtype=np.int64)
    bk.symbols = [inp.symbols[i] for i in keep]
    bk.t0, bk.t1, bk.N, bk.M = t0, t1, N, M
    bk.span0, bk.split, bk.last = inp.span0, inp.split, inp.last
    codes = sorted({g for g in inp.groups.values() if g != E.SHELL})
    bk.group_codes = codes
    grp = np.array([codes.index(inp.groups[s]) if s in inp.groups else -1 for s in bk.symbols], dtype=np.int16)
    fin = np.array([str(inp.sic(s) or "") in (K.BANK_SIC | K.FUND_SIC) for s in bk.symbols], dtype=bool)
    fun["names"] = M

    # pass 1: the cohort and what is known of a name-day from closes, highs, lows and volume alone
    cols = {k: [] for k in ("m", "t", "k", "px", "adv", "lr20", "lr5", "ladr", "r21", "r5", "r63", "x2", "adr", "ge20m")}
    reason = np.full((M, N), 254, dtype=np.uint8)
    for m, i in enumerate(keep):
        nm = Name(inp, i)
        fun["restart_jump"] += sum(1 for a, _ in nm.runs[1:] if int(nm.q[a] - nm.q[a - 1]) <= E.RESTART_GAP_SESSIONS)
        fun["restart_gap"] += sum(1 for a, _ in nm.runs[1:] if int(nm.q[a] - nm.q[a - 1]) > E.RESTART_GAP_SESSIONS)
        by_list = [inp.type_at(nm.sym, L) for L in range(len(inp.lists))]
        g = inp.groups.get(nm.sym)
        for a, z in nm.runs:
            q, c = nm.q[a:z], nm.c[a:z]
            lo, hi = int(np.searchsorted(q, t0)), int(np.searchsorted(q, t1, side="right"))
            if lo >= hi:
                continue
            adv = roll_mean(nm.dollars[a:z], V.AVG_VOL_WINDOW)
            px = nm.px[a:z]
            ok = []
            for k, (p, d, t) in enumerate(zip(px[lo:hi].tolist(), adv[lo:hi].tolist(), q[lo:hi].tolist()), lo):
                L = inp.list_at[t]
                typ = by_list[L] if L >= 0 else None
                why = E.cohort_reason(typ in K.TYPES, p, None if d != d else d, k, g)
                reason[m, t] = IN if why is None else REASONS.index(why)
                if why is None:
                    ok.append(k)
            if not ok:
                continue
            ok = np.array(ok)
            r = np.ones(c.size)
            r[1:] = c[1:] / c[:-1]
            jump = np.concatenate([[0], np.cumsum((r >= K.UNSPLIT_WATCH_RATIO) | (r <= 1 / K.UNSPLIT_WATCH_RATIO))])
            with np.errstate(all="ignore"):
                adr = (roll_mean(nm.h[a:z] / nm.l[a:z], V.ADR_PERIOD) - 1.0) * 100.0
                ladr = np.where(adr > 0, np.log(adr), np.nan)
                lr20, lr5 = (np.log1p(back_return(c, n) / 100.0) for n in (K.MATCH_RET_BARS, E.K))
            put = {"m": np.full(ok.size, m), "t": q[ok], "k": ok, "px": px[ok], "adv": adv[ok], "lr20": lr20[ok],
                   "lr5": lr5[ok], "ladr": ladr[ok], "r21": back_return(c, E.RS_SESSIONS)[ok],
                   "r5": back_return(c, K.RS_SIDE[0])[ok], "r63": back_return(c, K.RS_SIDE[1])[ok],
                   "x2": (jump[ok + 1] - jump[np.maximum(ok + 1 - K.JUMP_BARS, 0)]) > 0,
                   "adr": np.array([by_list[inp.list_at[t]] == K.TYPES[1] for t in q[ok]]),
                   "ge20m": adv[ok] >= V.SEPA_LIQUID_USD}
            for key, x in put.items():
                cols[key].append(x)
        if m % 2000 == 1999:
            log(f"cohort: {m + 1} of {M} names")
    dtypes = {"m": np.int32, "t": np.int16, "k": np.int16, "r21": np.float64, "r5": np.float64, "r63": np.float64,
              "x2": bool, "adr": bool, "ge20m": bool}
    pool = {k: np.concatenate(v).astype(dtypes.get(k, np.float32)) if v else np.zeros(0, dtypes.get(k, np.float32))
            for k, v in cols.items()}
    tier = np.ones(pool["m"].size, dtype=np.int8)                     # adv was tested in float64 above; thin = the rest
    adv64 = np.concatenate(cols["adv"]) if cols["adv"] else np.zeros(0)
    tier[adv64 >= V.LIQ_OK_USD] = 2
    tier[adv64 >= V.LIQ_DEEP_USD] = 3
    pool["tier"] = tier
    del cols, adv64
    span = reason[:, t0:t1 + 1]
    for code, name in enumerate(REASONS):
        fun[f"day_{name}"] = int((span == code).sum())
    fun["day_in"] = int((span == IN).sum())
    log(f"cohort: {pool['m'].size} name-days")

    # the middle return of each industry, each day, from the names in the cohort that day
    by_day = np.argsort(pool["t"], kind="stable")
    day = pool["t"][by_day]
    med = {"r21": {}, "r5": {}, "r63": {}}
    edges = np.flatnonzero(np.diff(day)) + 1
    for part in np.split(by_day, edges) if day.size else []:
        syms = [bk.symbols[m] for m in pool["m"][part]]
        for key in med:
            med[key][int(pool["t"][part[0]])] = E.group_medians(dict(zip(syms, pool[key][part].tolist())), inp.groups)
    bench = _bench(inp)

    # pass 2: the lines, the crosses, their facts and the first pullback
    P = pool["m"].size
    s9 = np.full(P, np.nan, dtype=np.float32)
    above = {30: np.zeros(P, bool), 21: np.zeros(P, bool)}
    up = {30: np.zeros((M, N), bool), 21: np.zeros((M, N), bool)}
    first_row = np.searchsorted(pool["m"], np.arange(M + 1))
    X = {k: [] for k in ("m", "t", "slow", "row", "stack")}
    facts, side, pb = [], [], {v: [] for v in ("pb",) + K.PB_SIDE}
    states = []
    for m, i in enumerate(keep):
        nm = Name(inp, i)
        r0, r1 = int(first_row[m]), int(first_row[m + 1])
        rows_t = pool["t"][r0:r1]
        for a, z in nm.runs:
            if z - a <= E.MIN_BARS:
                continue
            q, c = nm.q[a:z], nm.c[a:z]
            s = E.series(c)
            for slow in up:
                cr = E.up_crosses(s, slow)
                up[slow][m, q[cr]] = True
            lo, hi = r0 + int(np.searchsorted(rows_t, q[0])), r0 + int(np.searchsorted(rows_t, q[-1], side="right"))
            if lo < hi:
                k = pool["k"][lo:hi].astype(np.int64)
                e9 = np.array([np.nan if x is None else x for x in s["ema9"]])
                with np.errstate(all="ignore"):
                    s9[lo:hi] = 100.0 * (e9[k] / e9[k - E.K] - 1.0) / E.K
                for slow in up:
                    es = np.array([np.nan if x is None else x for x in s[f"ema{slow}"]])
                    above[slow][lo:hi] = e9[k] > es[k]
            b = [x[a:z] for x in (nm.o, nm.h, nm.l, nm.c, nm.v)]
            for pair, slow in E.PAIRS.items():
                for u in np.flatnonzero(up[slow][m, q]).tolist():
                    t = int(q[u])
                    if not t0 <= t <= t1:
                        continue
                    fun[f"{pair}_crosses"] += 1
                    if reason[m, t] != IN:
                        fun[f"{pair}_out_{REASONS[reason[m, t]]}"] += 1
                        continue
                    g = inp.groups.get(nm.sym)
                    f = E.facts(s, c, u, slow, bench["r21"].get(t), med["r21"].get(t, {}).get(g))
                    X["m"].append(m)
                    X["t"].append(t)
                    X["slow"].append(slow)
                    X["row"].append(r0 + int(np.searchsorted(rows_t, t)))
                    X["stack"].append(flag(None if s["sma50"][u] is None else s["ema30"][u] > s["sma50"][u]))
                    facts.append(slim(f))
                    extra = {"slope_slow": f["slope"][slow]}
                    for n, key in zip(K.RS_SIDE, ("r5", "r63")):
                        own = V.trailing_return(c[u - n:u + 1].tolist(), n, n) if u >= n else None
                        extra[f"rs_qqq_{n}"] = _minus(own, bench[key].get(t))
                        extra[f"rs_sector_{n}"] = _minus(own, med[key].get(t, {}).get(g))
                    side.append(extra)
                    if slow != E.CROSS_SLOW:
                        states.append(None)
                        continue
                    got = pullbacks(b, s, slow, u)
                    cid = len(facts) - 1
                    state = got["pb"][0]
                    for v, (st, k, touch) in got.items():
                        if st != E.SIGNAL:
                            continue
                        tk = int(q[k])
                        if tk > t1:
                            fun[f"{v}_after_span"] += 1
                            continue
                        if reason[m, tk] != IN:
                            fun[f"{v}_out_{REASONS[reason[m, tk]]}"] += 1
                            continue
                        tt = int(q[touch]) if touch is not None else -1
                        pb[v].append((cid, r0 + int(np.searchsorted(rows_t, tk)), tt, k - u))
                    states.append(state)
        if m % 1000 == 999:
            log(f"signals: {m + 1} of {M} names, {len(facts)} crosses")
    pool["s9"], pool["above30"], pool["above21"] = s9, above[30], above[21]
    pool["grp"], pool["fin"] = grp[pool["m"]], fin[pool["m"]]

    # day order: rows of one session side by side, names ascending
    order = np.lexsort((pool["m"], pool["t"]))
    new_row = np.empty(P, dtype=np.int64)
    new_row[order] = np.arange(P)
    bk.pool = {k: v[order] for k, v in pool.items()}
    bk.day_at = np.searchsorted(bk.pool["t"], np.arange(N + 1))
    bk.up = up
    bk.x = {k: np.array(v, dtype=np.int64) for k, v in X.items()}
    bk.x["row"] = new_row[bk.x["row"]] if len(facts) else bk.x["row"]
    bk.facts, bk.side, bk.states = facts, side, states
    bk.pb = {}
    for v, rows in pb.items():
        a = np.array(rows, dtype=np.int64).reshape(-1, 4)
        bk.pb[v] = {"cross": a[:, 0], "row": new_row[a[:, 1]] if P else a[:, 1], "touch": a[:, 2], "lag": a[:, 3]}
    bk.funnel = dict(fun)
    return bk


def _bench(inp) -> dict:
    """{"r21" | "r5" | "r63": {session: percent return of QQQ over that many of its own bars}}."""
    nm = Name(inp, inp.symbols.index(K.BENCH))
    c = [float(x) for x in nm.c]
    out = {}
    for key, n in (("r21", E.RS_SESSIONS), ("r5", K.RS_SIDE[0]), ("r63", K.RS_SIDE[1])):
        got = ((int(t), V.trailing_return(c, i, n)) for i, t in enumerate(nm.q))
        out[key] = {t: r for t, r in got if r is not None}
    return out


# ── cut points: the earlier half only ─────────────────────────────────────────────────────────────────────────────────
def cutpoints(bk) -> dict:
    """cutpoints.json. `x930` / `x921` are what the engine reads; the rest is the study's own. Reads no row whose entry is
    in the later half."""
    earlier = bk.x["t"] + 1 < bk.split
    out = {}
    for pair, slow in E.PAIRS.items():
        ids = np.flatnonzero(earlier & (bk.x["slow"] == slow))
        sl = [bk.facts[i]["slope"][E.CROSS_FAST] for i in ids]
        sp = [bk.facts[i]["spread_pct"] for i in ids]
        out[pair] = {"slope_min": float(np.quantile(sl, K.TERCILES[1])), "spread_max": float(np.quantile(sp, K.TERCILES[0]))}
    ids = np.flatnonzero(earlier & (bk.x["slow"] == E.CROSS_SLOW))
    rows, p = bk.x["row"][ids], bk.pool
    px = p["px"][rows].astype(np.float64)
    out["x930_slope_slow_min"] = float(np.quantile([bk.side[i]["slope_slow"] for i in ids], K.TERCILES[1]))
    out["price_bands"] = [float(np.quantile(px, q)) for q in K.TERCILES]
    out["match_sd"] = {"lr20": float(np.nanstd(p["lr20"][rows].astype(np.float64))), "lnpx": float(np.log(px).std()),
                       "ladr": float(np.nanstd(p["ladr"][rows].astype(np.float64))),
                       "lr5": float(np.nanstd(p["lr5"][rows].astype(np.float64)))}
    out["split_entry"], out["earlier_crosses"] = K.SPLIT_ENTRY, int(ids.size)
    return out


# ── arms ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def members(bk, cuts) -> dict:
    """{arm or side filter: int8 per cross, YES / NO / UNKNOWN}; a cross of the other pair is NO."""
    n = len(bk.facts)
    out = {k: np.zeros(n, dtype=np.int8) for k in K.ARMS + K.SIDE_FILTERS + ("x921_full",)}
    over = lambda x: None if x is None else x > 0                                               # noqa: E731
    for i, f in enumerate(bk.facts):
        for arm, got in E.arms(f, None if bk.states[i] is None else {"state": bk.states[i]}, cuts).items():
            out[arm][i] = flag(got)
        fl = E.filters(f, cuts)
        if f["pair"] == "x921":
            out["x921_full"][i] = flag(E._all(fl[k] for k in E.FULL_FILTERS))
            continue
        out["shrink"][i] = flag(fl["shrink"])
        ss = bk.side[i]["slope_slow"]
        out["slopes_both"][i] = flag(E._all((fl["fast"], None if ss is None else ss >= cuts["x930_slope_slow_min"])))
        for k in K.SIDE_FILTERS[2:]:
            out[k][i] = flag(over(bk.side[i][k]))
    return out


def signals(bk, mem) -> dict:
    """{arm or side arm: {"row": pool rows of the signal day, "cross": cross ids, "set": its control set}}, in day order.
    An arm filtered on the cross day uses the control set of its plain cross: its own signals are all up-crosses."""
    out = {}

    def put(name, cross, row, base):
        o = np.argsort(row, kind="stable")
        out[name] = {"row": np.asarray(row)[o], "cross": np.asarray(cross)[o], "set": base}

    for arm, got in mem.items():
        if arm in ("pb", "full_pb"):
            continue
        ids = np.flatnonzero(got == YES)
        put(arm, ids, bk.x["row"][ids], "x921" if arm.startswith("x921") else "x930")
    for v, d in bk.pb.items():
        put(v, d["cross"], d["row"], v)
        full = mem["full"][d["cross"]] == YES
        name = v.replace("pb", "full_pb", 1)
        put(name, d["cross"][full], d["row"][full], name)
    return out
