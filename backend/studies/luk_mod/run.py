"""The stages of the LUK-MODIFIED study (prereg.md). Offline: no download, no provider, no database.

    python -B -m studies.luk_mod.run STAGE --cache /insider --out /out [--stride N]

  size     counts, cut points, balance, detectable sizes. Reads no outcome and does not load `outcomes` or `walk`.
  freeze   sha256 of every file, input and version into freeze.json. Needs `size` first.
  events   signals and controls with the frozen cut points.
  analyze  outcomes, intervals, words -> results.json, headline_trades.json, chart_cases.json.
  report   report.md and measured.json.
  run      events, analyze and report in one process.

Exit codes: 2 = 09:30-16:05 ET on a weekday; 3 = bad arguments; 6 = an earlier stage is missing; 7 = a frozen file, input
or version is not the frozen one, there is no freeze, or `freeze` was given no commit, no image or uncommitted code.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from short_term_cross import vendor as V
from studies.st_cross import const as B
from studies.st_cross import run as BR

from . import const as K
from . import controls as C
from . import events as EV
from . import stats as S

ET, STAGES, ENGINE_FILES, WORK = BR.ET, BR.STAGES, BR.ENGINE_FILES, BR.WORK
Stop, say, write_text, write_json, read_json, sha256 = BR.Stop, BR.say, BR.write_text, BR.write_json, BR.read_json, BR.sha256
HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "st_cross"                                       # the harness this study stands on is frozen with it
BACKEND = HERE.parents[1]
PKG = BACKEND / "short_term_cross"
RULE_FILES = BR.RULE_FILES
READS_OUTCOMES = ("studies.st_cross.outcomes", "studies.luk_mod.outcomes", "studies.luk_mod.walk")


# ── the freeze ──────────────────────────────────────────────────────────────────────────────────────────────────
def frozen_code() -> dict:
    """{name in freeze.json: path} of every code file a stage may load."""
    out = {f"short_term_cross/{f}": PKG / f for f in ENGINE_FILES}
    out.update({f"studies/st_cross/{p.name}": p for p in sorted(BASE.glob("*.py"))})
    out.update({f"studies/luk_mod/{p.name}": p for p in sorted(HERE.glob("*.py"))})
    return out


def fingerprint(cache, out) -> dict:
    cache, out = Path(cache), Path(out)
    files = {k: sha256(p) for k, p in frozen_code().items()}
    for f in RULE_FILES + ("cutpoints.json",):
        if not (out / f).exists():
            raise Stop(6, f"{f} is missing in the output folder")
        files[f] = sha256(out / f)
    panel = {f"panel/{f}.npy": sha256(cache / "panel" / f"{f}.npy") for f in EV.FIELDS}
    panel.update({f"panel/{f}.json": sha256(cache / "panel" / f"{f}.json") for f in ("symbols", "sessions")})
    panel["massive/splits.json.gz"] = sha256(cache / "massive" / "splits.json.gz")
    panel.update({f"massive/{d}/": BR.sha256_folder(cache / "massive" / d) for d in ("types", "sic")})
    return {"files": files, "inputs": panel,
            "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
            "commit": os.environ.get("STUDY_COMMIT") or None, "image": os.environ.get("STUDY_IMAGE_ID") or None}


def freeze(cache, out):
    out = Path(out)
    old = BR._new_deviation(out)
    sizing = read_json(out / "sizing.json")
    if not sizing or not (out / "cutpoints.json").exists():
        raise Stop(6, "run `size` first")
    if sizing.get("stride"):
        raise Stop(6, "sizing.json is a smoke")
    BR._identity()
    now = fingerprint(cache, out)
    if sizing["cutpoints_sha256"] != now["files"]["cutpoints.json"]:
        raise Stop(7, "cutpoints.json is not the one `size` wrote")
    if sizing["code"] != {k: now["files"].get(k) for k in sizing["code"]} or set(sizing["code"]) != set(frozen_code()):
        raise Stop(7, "the code changed since `size`: run `size` again")
    now.update({"frozen_at": datetime.now(ET).isoformat(timespec="seconds"), "deviations": len(BR.deviation_lines(out)),
                "outcomes_seen": BR.outcomes_seen(out, old),
                "earlier": (old.get("earlier", []) + [{k: old[k] for k in ("frozen_at", "files", "deviations")}]) if old else []})
    write_json(out / "freeze.json", now)
    say(f"frozen: {len(now['files'])} files, {len(now['inputs'])} inputs")


def check_freeze(cache, out) -> dict:
    frozen = read_json(Path(out) / "freeze.json")
    if not frozen:
        raise Stop(7, "no freeze.json: run `size`, then `freeze`")
    now = fingerprint(cache, out)
    bad = BR.mismatches(frozen, now)
    if bad:
        raise Stop(7, "not the frozen study: " + ", ".join(bad))
    say(f"the frozen study: commit {now['commit']}, image {now['image']}")
    return frozen


def check_closure():
    extra = sorted(BR.loaded_app_files() - set(frozen_code()))
    if extra:
        raise Stop(7, "loaded a file that is not in the freeze: " + ", ".join(extra))


# ── size ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _shares(bk) -> dict:
    """What the signals are made of, later half. Counts only: nothing after the signal bar is read."""
    p = bk.pool
    later = {s: x["row"][p["t"][x["row"]].astype(np.int64) + 1 >= bk.split] for s, x in bk.sig.items()}
    share = lambda x: float(np.mean(x)) if len(x) else None                                      # noqa: E731

    def again(s):
        r = later[s]
        seen = np.cumsum(bk.own[s], axis=1, dtype=np.int32)
        m, t = p["m"][r], p["t"][r].astype(np.int64)
        return share(seen[m, t - 1] - seen[m, np.maximum(t - 1 - B.RECENT_SESSIONS, 0)] > 0)
    per_day = np.bincount(p["t"][later[K.PRIMARIES[0][0]]], minlength=bk.N)[bk.split - 1:bk.t1 + 1]
    return {"early_confirmed_same_bar": {a: share(np.isin(later[a], later[b])) for a, b in
                                         (("S_bull_early", "S_bull_conf"), ("S_bear_early", "S_bear_conf"))},
            "true_turn": {s: share(p["turn_bear" if "bear" in s else "turn_bull"][later[s]]) for s in K.CONF_ARMS},
            "same_arm_in_20_sessions_before": {s: again(s) for s in K.SIDE_ARMS},
            "watch_quiet": share(p["quiet"][later["S_watch"]]),
            "window_out_of_zone_on_the_turn_bar": {s: share(p["zone"][later[s]] != EV.YES) for s in ("W_bull_conf", "W_bear_conf")},
            "opened_over_one_range_away": {s: share(p["gap_open"][later[s]]) for s in K.SIDE_ARMS},
            "zone_was_already_on": {
                s: share(~np.isin(later[s], later[s.replace("ND", "N", 1).replace("PT", "N", 1)]))
                for s in ("ND_bull_conf", "ND_bear_conf", "PT_bull_conf", "PT_bear_conf")},
            "headline_signals_a_day": [float(np.percentile(per_day, q)) for q in (10, 50, 90, 100)]}


def sizing(bk, cuts, *, log) -> dict:
    ctrl = C.match_all(bk, bk.sig, cuts, rows_of=lambda s: ("main",), log=log)
    sigs, balance = {}, []
    far = {side: EV.signal_stop(bk.pool, side) for side in K.SIDE_NAME}
    for s, x in bk.sig.items():
        rows, tab = x["row"], ctrl[s]["main"]
        plain = BR._halves(bk, rows)
        sigs[s] = {"earlier": plain["earlier"]["n"], "later": plain["later"]["n"], "later_dates": plain["later"]["dates"],
                   "later_names": plain["later"]["names"], "thinned_later": {}, "detectable": {}}
        sides = [a.side for a in K.ARMS if a.sig == s]
        for h in K.HORIZONS:
            thin = BR._halves(bk, rows, h)
            sigs[s]["thinned_later"][h] = n = thin["later"]["n"]
            level = K.LEVEL_PRIMARY if (s, h) in K.PRIMARIES else S.bonferroni_level(K.N_OTHER_CELLS)
            sigs[s]["detectable"][h] = S.mde(n, B.INSIDER_SD[h], level, k=V.N_CONTROLS)
            for half in ("later", "earlier"):
                at = thin[half]["at"]
                b = C.balance(bk.pool, rows[at], tab[at])
                gaps = {K.SIDE_NAME[q]: C.stop_gap(far[q], rows[at], tab[at]) for q in sides}
                balance.append({"arm": s, "h": h, "half": half, **b, "no_word": C.balance_fails(b), "stop_gap": gaps})
    flags = {}
    for name, arm in K.FB_SPLIT:
        r = bk.sig[arm]["row"]
        got = EV.flag(bk.pool, cuts, name, arm, r[bk.pool["t"][r].astype(np.int64) + 1 >= bk.split])
        flags[f"{name} in {arm}"] = {"pass": int((got == EV.YES).sum()), "fail": int((got == EV.NO).sum()),
                                     "unknown": int((got == EV.UNKNOWN).sum())}
    days = np.diff(bk.day_at)[bk.split - 1:bk.t1 + 1]
    return {"funnel": bk.funnel, "signals": sigs, "balance": balance, "splits_later": flags, "shares": _shares(bk),
            "later_sessions": bk.last - bk.split + 1, "earlier_sessions": bk.split - bk.span0,
            "cohort_names_a_day_later": float(np.median(days)), "n_other_cells": K.N_OTHER_CELLS,
            "level_others": S.bonferroni_level(K.N_OTHER_CELLS),
            "no_industry_share": float((bk.pool["grp"] < 0).mean()), "adr_share": float(bk.pool["adr"].mean())}


def size(cache, out, stride=None):
    out = Path(out)
    if stride:
        out = out / "smoke"
    else:
        BR._new_deviation(out)
    t = time.time()
    code = {k: sha256(p) for k, p in frozen_code().items()}
    bk = EV.build(EV.Inputs(cache, PKG / "groups.json"), stride=stride, log=say)
    say(f"signals built in {time.time() - t:.0f} s")
    write_json(out / "cutpoints.json", EV.cutpoints(bk))
    cuts = read_json(out / "cutpoints.json")                          # what every later stage will read
    got = sizing(bk, cuts, log=say)
    got.update({"stride": stride, "cutpoints": cuts, "cutpoints_sha256": sha256(out / "cutpoints.json"), "code": code,
                "seconds": round(time.time() - t, 1), "written_at": datetime.now(ET).isoformat(timespec="seconds")})
    write_json(out / "sizing.json", got)
    from . import report as R
    write_text(out / "sizing.md", R.sizing_md(read_json(out / "sizing.json")))
    if any(m in sys.modules for m in READS_OUTCOMES):
        raise Stop(7, "`size` loaded a module that reads later bars")
    say(f"size done in {time.time() - t:.0f} s: {out / 'sizing.md'}")


# ── events ──────────────────────────────────────────────────────────────────────────────────────────────────────
META = ("symbols", "funnel", "group_codes", "t0", "t1", "span0", "split", "last", "N", "M", "tau")


def events(cache, out, frozen):
    out, t = Path(out), time.time()
    cuts = read_json(out / "cutpoints.json")
    bk = EV.build(EV.Inputs(cache, PKG / "groups.json"), tau=cuts["tau"], log=say)
    ctrl = C.match_all(bk, bk.sig, cuts, rows_of=K.match_rows, log=say)
    flat = {f"pool.{k}": v for k, v in bk.pool.items()}
    flat.update({f"sig.{s}.row": x["row"] for s, x in bk.sig.items()})
    flat.update({f"ctrl.{s}.{r}": x for s, rows in ctrl.items() for r, x in rows.items()})
    flat["names"], flat["day_at"] = bk.names, bk.day_at
    work = out / WORK
    work.mkdir(parents=True, exist_ok=True)
    np.savez(work / "events.part.npz", **flat)
    (work / "events.part.npz").replace(work / "events.npz")
    write_json(work / "events.json", {**{k: getattr(bk, k) for k in META}, "frozen_at": frozen["frozen_at"],
                                      "npz_sha256": sha256(work / "events.npz")})
    say(f"events done in {time.time() - t:.0f} s: {sum(x['row'].size for x in bk.sig.values())} signals")


def load_events(out, frozen):
    work = Path(out) / WORK
    meta = read_json(work / "events.json")
    if not meta or not (work / "events.npz").exists():
        raise Stop(6, "run `events` first")
    if meta["frozen_at"] != frozen["frozen_at"] or meta["npz_sha256"] != sha256(work / "events.npz"):
        raise Stop(7, "events.npz was not written under this freeze: run `events` again")
    bk = EV.Book()
    for k in META:
        setattr(bk, k, meta[k])
    bk.pool, bk.sig, ctrl = {}, {}, {}
    with np.load(work / "events.npz") as z:
        for key in z.files:
            head, _, rest = key.partition(".")
            if head == "pool":
                bk.pool[rest] = z[key]
            elif head == "sig":
                s = rest.rsplit(".", 1)[0]
                bk.sig[s] = {"row": z[key], "set": s}
            elif head == "ctrl":
                s, r = rest.rsplit(".", 1)
                ctrl.setdefault(s, {})[r] = z[key]
            else:
                setattr(bk, key, z[key])
    return bk, ctrl


# ── analyze ─────────────────────────────────────────────────────────────────────────────────────────────────────
class Market:
    """The printed prices of the cohort's names, and the outcome tables of one hold and side."""

    def __init__(self, cache, bk, cuts):
        from . import outcomes as O
        self.O, self.bk, self.cuts = O, bk, cuts
        self.inp = inp = EV.Inputs(cache, PKG / "groups.json")
        self.panel = {f: np.asarray(inp.panel[f][bk.names]) for f in ("o", "h", "l", "c")}
        self.panel["sessions"] = inp.sessions
        fin = np.isfinite(self.panel["c"])
        self.last = np.where(fin.any(axis=1), fin.shape[1] - 1 - np.argmax(fin[:, ::-1], axis=1), -1)
        self.table = O.SplitTable(inp.sessions, {m: inp.splits[s] for m, s in enumerate(bk.symbols) if inp.splits.get(s)})

    def tables(self, h, side) -> dict:
        """The three lines, and `stop_low` where a primary cell asks for it."""
        lines = K.LINES + ((K.WORST_LINE,) if any(x == h and K.ARM[a].side == side for a, x in K.PRIMARIES) else ())
        got = self.O.of_pool(self.panel, self.bk.pool, self.bk.day_at, self.bk.t0, self.bk.t1, h, self.table, self.last, K.RULES,
                             side=side, k_same=self.cuts["stop_k"][K.SIDE_NAME[side]], lines=lines)
        say(f"outcomes: {h} sessions {K.SIDE_NAME[side]}, {int(got['stop']['ok'].sum())} name-days")
        return got


def _table(cx, arm, row="main", mask=None, gone=False):
    """The trades of one arm on the line `cx` stands on, optionally under a filter on its signals. Filter first, then thin."""
    sig = K.ARM[arm].sig
    r, c = cx.sig[sig]["row"], cx.ctrl[sig][row]
    if mask is not None:
        r, c = r[mask], c[mask]
    return S.trades(cx, r, c, gone)


def _robust_tables(cx, arm, rows) -> dict:
    """Later-half trades of each robust row. `cx` holds the three lines; every row but `hold` reads the line of the word."""
    p, r, same = cx.pool, cx.sig[K.ARM[arm].sig]["row"], cx.on(K.WORD_LINE)
    make = {"vanish_m100": lambda: _table(same, arm, gone=True)["later"],
            "above": lambda: _table(same, arm, "above")["later"],
            "ge20m": lambda: _table(same, arm, "ge20m", mask=p["ge20m"][r])["later"],
            "no_fin": lambda: _table(same, arm, "no_fin", mask=~p["fin"][r])["later"],
            "hold": lambda: _table(cx.on("hold"), arm)["later"]}
    return {k: make[k]() for k in rows}


def cells(cx, *, arms, primaries, level_primary, level_others, robust) -> list:
    """Every arm of the loaded side at the loaded hold. The word is read on `stop_same` (§12); `hold` and
    the 5-bar `stop` stand beside it."""
    from . import verdict as W
    out, same, h = [], cx.on(K.WORD_LINE), cx.h
    for arm in arms:
        T = _table(same, arm)
        first = (arm, h) in primaries
        b = S.stat_block(same, T["later"], level_primary if first else level_others)
        earlier = S.S.counts(same, T["earlier"])
        earlier.update({k: S.S._mean(T["earlier"][k]) for k in ("XN", "XG", "AN")})
        rows = robust(K.ARM[arm])
        row = {"arm": arm, "h": h, "side": K.SIDE_NAME[cx.side], "primary": first, "later": b, "earlier": earlier,
               "balance": BR._balance(same, T["later"]), "hold_line": S.beside(cx.on("hold"), _table(cx.on("hold"), arm)["later"]),
               "own_stop": {**S.beside(cx.on(K.OWN_LINE), _table(cx.on(K.OWN_LINE), arm)["later"]), "note": K.BIAS},
               "robust": S.robust_rows(same, _robust_tables(cx, arm, rows), rows), "placebo": S.placebo_p2(same, T["later"]),
               "match5": S.beside(same, _table(same, arm, "match5")["later"]) if first else None,
               "worst_fill": S.beside(cx.on(K.WORST_LINE), _table(cx.on(K.WORST_LINE), arm)["later"]) if first else None}
        row["word"], row["why"] = W.word(b, side=cx.side, balance_fails=row["balance"]["no_word"], robust=row["robust"],
                                         placebo=row["placebo"], earlier=earlier, limits=BR.limits())
        row["reads"] = W.sentence(row["word"], row["why"], b.get("realised_size"), cx.side)
        out.append(row)
        say(f"cell {arm} {h}: {b['trades']} trades")
    return out


def family_b(cx, *, split_rows, between, level) -> list:
    from . import verdict as W
    out, same = [], cx.on(K.WORD_LINE)
    mine = lambda arm: K.ARM[arm].side == cx.side                                                # noqa: E731

    def add(name, a, b):
        later, earlier = (S.difference(same, a[q], b[q], level) for q in ("later", "earlier"))
        fails = [f"{side}: {w}" for side, T in (("first", a["later"]), ("second", b["later"]))
                 for w in BR._balance(same, T)["no_word"]]
        word, why = W.family_word(later, balance_fails=fails, earlier=earlier, limits=BR.limits())
        out.append({"row": name, "h": cx.h, "side": K.SIDE_NAME[cx.side], "later": later, "earlier": earlier, "word": word,
                    "why": why, "reads": W.sentence(word, why, later.get("realised_size"), cx.side)})

    for name, arm in split_rows:
        if mine(arm):                                                 # the arm is thinned once; the same trades are then split
            base = _table(same, arm)
            got = {q: EV.flag(cx.pool, cx.cuts, name, arm, T["row"]) for q, T in base.items()}
            add(f"{name}: pass - fail inside {arm}", *({q: S.subset(T, got[q] == want) for q, T in base.items()}
                                                       for want in (EV.YES, EV.NO)))
    for a, b in between:
        if mine(a):
            add(f"{a} - {b}", _table(same, a), _table(same, b))
    say(f"family B: {cx.h} sessions {K.SIDE_NAME[cx.side]}")
    return out


def side_rows(cx) -> list:
    """Labelled rows, no word, `stop_same` line. 95% intervals by date, not corrected for the number of rows."""
    out, p, same = [], cx.pool, cx.on(K.WORD_LINE)
    rows_of = lambda arm: cx.sig[K.ARM[arm].sig]["row"]                                          # noqa: E731
    add = lambda name, arm, T: out.append(BR._side(same, name, arm, T))                          # noqa: E731
    for arm in (a.key for a in K.ARMS if a.side == cx.side):
        r = rows_of(arm)
        if arm in K.CONF_ARMS:
            turn = p["turn_bull" if cx.side == K.LONG else "turn_bear"]
            add("true_turn", arm, _table(same, arm, mask=turn[r])["later"])
        if arm in K.WATCH_ARMS:
            add("quiet_watch", arm, _table(same, arm, mask=p["quiet"][r])["later"])
        if arm not in K.SIDE_ARMS:
            continue
        for name, m in {"no_unfiled_x2": ~p["x2"][r], "adr_only": p["adr"][r]}.items():
            add(name, arm, _table(same, arm, mask=m)["later"])
        for name in ("match_bin", "match5", "match_ind"):
            add(name, arm, _table(same, arm, name)["later"])
        for name, T in _robust_tables(cx, arm, ("above", "ge20m", "no_fin")).items():
            add(name, arm, T)
    say(f"side rows: {cx.h} sessions {K.SIDE_NAME[cx.side]}")
    return out


def year_rows(cx) -> list:
    """§11, §12: every entry year of the S, ND and PT confirmed arms of the loaded side, on `stop_same` and on `stop`, no word."""
    out = []
    for arm in (a for a in K.YEAR_ARMS if K.ARM[a].side == cx.side):
        for line in (K.WORD_LINE, K.OWN_LINE):
            on, T = cx.on(line), S.joined(_table(cx.on(line), arm))
            low = line == K.OWN_LINE and (arm, cx.h) in K.PRIMARIES   # the worst fill is a stress of the 5-bar stop
            worst = S.joined(_table(cx.on(K.WORST_LINE), arm)) if low else None
            out += [{"arm": arm, "line": line, "side": K.SIDE_NAME[cx.side], "h": cx.h, **S.year_row(on, T, y, worst)} for y in K.YEARS]
    say(f"years: {cx.h} sessions {K.SIDE_NAME[cx.side]}")
    return out


def headline_rows(cx, market, arm, line) -> list:
    """Every later-half trade of a primary cell on one line, with its stop and its controls. Prices are on the share basis of the
    entry day."""
    bk, iso = cx.bk, market.inp.iso
    T, H, side = _table(cx.on(line), arm)["later"], cx.tables["hold"], cx.side
    out = []
    for i, r in enumerate(T["row"].tolist()):
        m, j = int(T["m"][i]), int(T["j"][i])
        entry = float(market.panel["o"][m, j])
        out.append({"symbol": bk.symbols[m], "arm": arm, "line": line, "side": K.SIDE_NAME[side], "signal_day": iso[j - 1], "entry_day": iso[j],
                    "entry": entry, "stop": entry * (1.0 - side * float(T["risk"][i]) / 100.0),
                    "exit_day": iso[j + int(T["held"][i]) - 1], "exit": entry * (1.0 + side * float(T["gross"][i]) / 100.0),
                    "sessions_held": int(T["held"][i]),
                    "stopped": bool(T["stopped"][i]), "vanished": bool(T["vanished"][i]), "hold_net": float(H["net"][r]),
                    **{k: float(T[k][i]) for k in ("gross", "AN", "XN", "XG", "R", "dist_a", "mae", "mfe")},
                    "gap_pct": float(cx.pool["g"][r]), "gap_ranges": float(cx.pool["G"][r]),
                    "controls": [bk.symbols[int(bk.pool["m"][c])] for c in T["ctrl"][i].tolist() if c >= 0]})
    return out


CASE_KEYS = ("symbol", "arm", "line", "side", "signal_day", "entry_day", "entry", "stop", "exit_day", "exit", "stopped", "sessions_held", "R",
             "gap_pct", "gap_ranges")


def chart_cases(rows, n=K.CHART_CASES) -> dict:
    """§11, by rule: the n lowest and n highest net R and n random trades of one arm. Symbols, days and prices, no bars. The random
    ones are drawn from all trades, so one may also be among the lowest or the highest."""
    by_r = sorted(rows, key=lambda x: (x["R"], x["entry_day"], x["symbol"]))
    some = np.random.default_rng(K.SEED).permutation(len(rows))[:n]
    slim = lambda xs: [{k: x[k] for k in CASE_KEYS} for x in xs]                                 # noqa: E731
    return {"lowest": slim(by_r[:n]), "highest": slim(by_r[::-1][:n]), "random": slim(rows[i] for i in sorted(some.tolist()))}


def in_order(rows, names, key) -> list:
    """Back in the order of the lists in const, then by hold."""
    at = {n: i for i, n in enumerate(names)}
    return sorted(rows, key=lambda r: (at[r[key]], r["h"]))


def analyze(cache, out, frozen):
    from . import walk as WK
    out, t = Path(out), time.time()
    bk, ctrl = load_events(out, frozen)
    cuts = read_json(out / "cutpoints.json")
    cx = S.Context(bk, bk.sig, ctrl, cuts, draws=V.BOOT_DRAWS, sets=V.PLACEBO_SETS, seed=K.SEED)
    market = Market(cache, bk, cuts)
    cx.year_of = np.array([d.year for d in market.inp.sessions])
    walked = WK.walks(market.inp, bk, bk.sig)
    say("state walk read")
    others = S.bonferroni_level(K.N_OTHER_CELLS)
    got = {k: [] for k in ("cells", "family_b", "side_rows", "date_shift", "paired", "years")}
    head, own = {}, {}                                                # the trades of the word, and the same arms with the 5-bar stop
    for h in K.HORIZONS:
        for side in (K.LONG, K.SHORT):
            cx.load(h, side, {})                                      # let go of the last tables before the next are made
            cx.load(h, side, market.tables(h, side))
            arms = tuple(a.key for a in K.ARMS if a.side == side)
            got["cells"] += cells(cx, arms=arms, primaries=K.PRIMARIES, level_primary=K.LEVEL_PRIMARY, level_others=others, robust=K.robust_rows)
            got["family_b"] += family_b(cx, split_rows=K.FB_SPLIT, between=K.FB_BETWEEN, level=others)
            got["side_rows"] += side_rows(cx)
            same, stop = cx.on(K.WORD_LINE), cx.on(K.OWN_LINE)
            for arm in K.SIDE_ARMS:
                if arm in arms:
                    got["date_shift"].append({"arm": arm, "h": h, **S.date_shift(same, _table(same, arm)["later"])})
            got["paired"].append(WK.paired(stop, walked))                 # C5 names the `stop` result
            if h == K.YEAR_H:
                got["years"] += year_rows(cx)
            for a in (a for a, x in K.PRIMARIES if x == h and K.ARM[a].side == side):
                head[a], own[a] = (headline_rows(cx, market, a, line) for line in (K.WORD_LINE, K.OWN_LINE))
            del same, stop                                            # they hold two of the tables
    fam = [f"{n}: pass - fail inside {a}" for n, a in K.FB_SPLIT] + [f"{a} - {b}" for a, b in K.FB_BETWEEN]
    got["cells"], got["family_b"] = in_order(got["cells"], list(K.ARM), "arm"), in_order(got["family_b"], fam, "row")
    order = list(K.YEAR_ARMS)
    got["years"].sort(key=lambda r: (order.index(r["arm"]), K.LINES.index(r["line"]) == 0, r["year"]))
    pick = {a: sorted(np.random.default_rng(K.SEED).permutation(len(x))[:30].tolist()) for a, x in head.items()}
    write_json(out / "headline_trades.json", head)
    write_json(out / "chart_cases.json", {
        "what": f"{K.CHART_CASES} lowest, {K.CHART_CASES} highest net R and {K.CHART_CASES} random trades per arm, later half, `stop` line (the 5-bar stop); "
                "prices on the share basis of the entry day", "h": K.YEAR_H, "frozen_at": frozen["frozen_at"],
        "arms": {a: chart_cases(x) for a, x in own.items()}})
    write_json(out / "results.json", {
        **got, "walk": WK.summary(walked), "hand_check": {a: [head[a][i] for i in at] for a, at in pick.items()}, "funnel": bk.funnel,
        "group_codes": bk.group_codes, "stop_k": cuts["stop_k"], "n_other_cells": K.N_OTHER_CELLS, "frozen_at": frozen["frozen_at"],
        "seconds": round(time.time() - t, 1), "level_primary": K.LEVEL_PRIMARY, "level_others": others})
    say(f"analyze done in {time.time() - t:.0f} s")


def report(cache, out, frozen):
    from . import report as R
    out = Path(out)
    res = read_json(out / "results.json")
    if not res:
        raise Stop(6, "run `analyze` first")
    if res["frozen_at"] != frozen["frozen_at"]:
        raise Stop(7, "results.json was not written under this freeze")
    write_text(out / "report.md", R.report_md(res, read_json(out / "sizing.json"), frozen, BR.deviation_lines(out)))
    write_json(out / "measured.json", R.measured(res, frozen))
    say(f"report: {out / 'report.md'}")


# ── command line ────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="luk_mod", description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--cache", required=True, help="the insider study's cache folder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stride", type=int, help="size only: every Nth name, into <out>/smoke")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 3 if exc.code else 0
    try:
        if BR.in_session(now or datetime.now(ET)):
            raise Stop(2, "refused: 09:30-16:05 ET on a weekday")
        if a.stride is not None and (a.stage != "size" or a.stride < 2):
            raise Stop(3, "--stride belongs to `size` and is 2 or more")
        if a.stage == "size":
            size(a.cache, a.out, a.stride)
        elif a.stage == "freeze":
            freeze(a.cache, a.out)
        else:
            frozen = check_freeze(a.cache, a.out)
            for name, fn in (("events", events), ("analyze", analyze), ("report", report)):
                if a.stage in (name, "run"):
                    fn(a.cache, a.out, frozen)
        check_closure()
    except Stop as exc:
        say(f"stopped ({exc.code}): {exc.why}")
        return exc.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
