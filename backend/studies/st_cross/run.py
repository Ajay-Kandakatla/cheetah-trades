"""The stages of the Short-Term Cross study (spec rev 2 §3.8). Offline: no download, no provider, no database.

    python -B -m studies.st_cross.run STAGE --cache /insider --out /out [--stride N]

  size     counts, cut points, balance, detectable sizes. Reads no outcome and does not load `outcomes`.
  freeze   sha256 of every file, input and version into freeze.json. Needs `size` first.
  events   signals and controls with the frozen cut points.
  analyze  outcomes, intervals, words -> results.json.
  report   report.md and measured.json.
  run      events, analyze and report in one process.

Exit codes: 2 = 09:30-16:05 ET on a weekday; 3 = bad arguments; 6 = an earlier stage is missing; 7 = a frozen file, input
or version is not the frozen one, there is no freeze, or `freeze` was given no commit, no image or uncommitted code.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from short_term_cross import engine as E
from short_term_cross import vendor as V

from . import const as K
from . import controls as C
from . import events as EV
from . import stats as S

ET = ZoneInfo("America/New_York")
HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1]
PKG = BACKEND / "short_term_cross"
CLOSED = (dtime(9, 30), dtime(16, 5))
STAGES = ("size", "freeze", "events", "analyze", "report", "run")
RULE_FILES = ("prereg.md", "run.sh")                                  # in the output folder
ENGINE_FILES = ("__init__.py", "vendor.py", "engine.py", "groups.json")
WORK = "work"


class Stop(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code, self.why = code, why


def say(msg):
    print(f"{datetime.now(ET):%H:%M:%S} {msg}", flush=True)


# ── files ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _plain(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(type(o).__name__)


def _finite(o):
    if isinstance(o, dict):
        return {str(k): _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    return o


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_json(path, obj):
    write_text(path, json.dumps(_finite(obj), default=_plain, indent=1, sort_keys=True, allow_nan=False) + "\n")


def read_json(path):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for part in iter(lambda: fh.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def sha256_folder(path) -> str:
    """One sha for a folder of many small files: every name and its own sha, sorted."""
    h = hashlib.sha256()
    for p in sorted(Path(path).iterdir()):
        if p.is_file():
            h.update(f"{p.name} {sha256(p)}\n".encode())
    return h.hexdigest()


# ── the freeze ────────────────────────────────────────────────────────────────────────────────────────────────────────
def frozen_code() -> dict:
    """{name in freeze.json: path} of every code file a stage may load."""
    out = {f"short_term_cross/{f}": PKG / f for f in ENGINE_FILES}
    out.update({f"studies/st_cross/{p.name}": p for p in sorted(HERE.glob("*.py"))})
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
    panel.update({f"massive/{d}/": sha256_folder(cache / "massive" / d) for d in ("types", "sic")})
    return {"files": files, "inputs": panel,
            "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
            "commit": os.environ.get("STUDY_COMMIT") or None, "image": os.environ.get("STUDY_IMAGE_ID") or None}


def mismatches(frozen, now) -> list:
    bad = []
    for part in ("files", "inputs", "versions"):
        a, b = frozen.get(part) or {}, now[part]
        bad += [f"{part}: {k}" for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    return bad + [k for k in ("commit", "image") if frozen.get(k) != now[k]]


def deviation_lines(out) -> list:
    """The dated lines of deviations.md: `- 2026-…`."""
    p = Path(out) / "deviations.md"
    return [x for x in p.read_text(encoding="utf-8").splitlines() if x.startswith("- 20")] if p.exists() else []


def _new_deviation(out):
    """After a freeze, nothing before it may change without one more dated line in deviations.md."""
    old = read_json(Path(out) / "freeze.json")
    if old and len(deviation_lines(out)) <= old["deviations"]:
        raise Stop(7, "freeze.json exists; a change needs a dated line in deviations.md first")
    return old


def _identity():
    """A freeze names one commit and one image: a missing one would equal a missing one later (None == None)."""
    commit, image = ((os.environ.get(k) or "").strip() for k in ("STUDY_COMMIT", "STUDY_IMAGE_ID"))
    if not commit or not image:
        raise Stop(7, "no freeze without " + " and ".join(k for k, v in (("a commit id", commit), ("an image id", image)) if not v))
    if commit.endswith("-dirty"):
        raise Stop(7, "the code is not committed: commit it, then `size`, then `freeze`")


def outcomes_seen(out, old) -> bool:
    """Did `analyze` write a result before this freeze? Kept from freeze to freeze, also when the files are gone."""
    return bool(old and old.get("outcomes_seen")) or any((Path(out) / f).exists() for f in ("results.json", "headline_trades.json"))


def freeze(cache, out):
    out = Path(out)
    old = _new_deviation(out)
    sizing = read_json(out / "sizing.json")
    if not sizing or not (out / "cutpoints.json").exists():
        raise Stop(6, "run `size` first")
    if sizing.get("stride"):
        raise Stop(6, "sizing.json is a smoke")
    _identity()
    now = fingerprint(cache, out)
    if sizing["cutpoints_sha256"] != now["files"]["cutpoints.json"]:
        raise Stop(7, "cutpoints.json is not the one `size` wrote")
    if sizing["code"] != {k: now["files"][k] for k in sizing["code"]}:
        raise Stop(7, "the code changed since `size`: run `size` again")
    now.update({"frozen_at": datetime.now(ET).isoformat(timespec="seconds"), "deviations": len(deviation_lines(out)),
                "outcomes_seen": outcomes_seen(out, old),
                "earlier": (old.get("earlier", []) + [{k: old[k] for k in ("frozen_at", "files", "deviations")}]) if old else []})
    write_json(out / "freeze.json", now)
    say(f"frozen: {len(now['files'])} files, {len(now['inputs'])} inputs")


def check_freeze(cache, out) -> dict:
    frozen = read_json(Path(out) / "freeze.json")
    if not frozen:
        raise Stop(7, "no freeze.json: run `size`, then `freeze`")
    bad = mismatches(frozen, fingerprint(cache, out))
    if bad:
        raise Stop(7, "not the frozen study: " + ", ".join(bad))
    return frozen


def loaded_app_files() -> set:
    """Every module file outside the standard library and site-packages, relative to backend/."""
    skip = tuple(str(Path(p).resolve()) for p in {sys.base_prefix, sys.prefix, sys.exec_prefix, os.path.dirname(os.__file__)})
    got = set()
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f or name == "__main__":
            continue
        p = Path(f).resolve()
        if "site-packages" in p.parts or "dist-packages" in p.parts or str(p).startswith(skip):
            continue
        got.add(str(p.relative_to(BACKEND)) if BACKEND in p.parents else str(p))
    return got


def check_closure():
    extra = sorted(loaded_app_files() - set(frozen_code()))
    if extra:
        raise Stop(7, "loaded a file that is not in the freeze: " + ", ".join(extra))


# ── size ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _halves(bk, rows, h=None) -> dict:
    """Signals per half; with h, after thinning each half on its own."""
    j, m = bk.pool["t"][rows].astype(np.int64) + 1, bk.pool["m"][rows]
    out = {}
    for half, side in (("earlier", j < bk.split), ("later", j >= bk.split)):
        keep = S.thin(j[side], m[side], h)[0] if h else np.ones(int(side.sum()), dtype=bool)
        out[half] = {"n": int(keep.sum()), "dates": int(np.unique(j[side][keep]).size),
                     "names": int(np.unique(m[side][keep]).size), "at": np.flatnonzero(side)[keep]}
    return out


def _pullback_line(bk, sig, v) -> dict:
    r, x = sig["row"], sig["cross"]
    later = bk.pool["t"][r] + 1 >= bk.split
    lag = bk.pool["t"][r] - bk.x["t"][x]
    return {"earlier": int((~later).sum()), "later": int(later.sum()), "dates": int(np.unique(bk.pool["t"][r][later]).size),
            "names": int(np.unique(bk.pool["m"][r][later]).size),
            "median_sessions_after_cross": float(np.median(lag[later])) if later.any() else None}


def sizing(bk, cuts, *, log) -> dict:
    mem = EV.members(bk, cuts)
    sig = EV.signals(bk, mem)
    base = {a: sig[a] for a in sig if a in K.ARMS or a in K.SIDE_FILTERS}
    ctrl = C.match_all(bk, base, cuts, rows_of=lambda s: ("main",), log=log)
    later = bk.x["t"] + 1 >= bk.split
    arms, balance = {}, []
    for a in base:
        rows = sig[a]["row"]
        plain = _halves(bk, rows)
        arms[a] = {"earlier": plain["earlier"]["n"], "later": plain["later"]["n"], "later_dates": plain["later"]["dates"],
                   "later_names": plain["later"]["names"], "thinned_later": {}, "detectable": {}}
        if a in mem:
            pair = E.PAIRS["x921" if a.startswith("x921") else "x930"]
            unknown = (mem[a] == EV.UNKNOWN) & (bk.x["slow"] == pair)
            arms[a]["unknown_later"] = int((unknown & later).sum())
        tab = C.lookup(sig, ctrl, a)
        for h in K.HORIZONS:
            thin = _halves(bk, rows, h)
            n = thin["later"]["n"]
            arms[a]["thinned_later"][h] = n
            primary = (a, h) == (K.PRIMARY_ARM, K.PRIMARY_H)
            level = K.CI_PCT if primary else S.bonferroni_level(K.N_OTHER_CELLS)
            arms[a]["detectable"][h] = S.mde(n, K.INSIDER_SD[h], level, k=V.N_CONTROLS)
            if a in K.ARMS:
                for half in ("later", "earlier"):
                    at = thin[half]["at"]
                    b = C.balance(bk.pool, rows[at], tab[at])
                    balance.append({"arm": a, "h": h, "half": half, **b, "no_word": C.balance_fails(b)})
    pbs = {v: {"plain": _pullback_line(bk, sig[v], v), "full": _pullback_line(bk, sig[v.replace("pb", "full_pb", 1)], v)}
           for v in ("pb",) + K.PB_SIDE}
    plain = (bk.x["slow"] == E.CROSS_SLOW) & later
    full = plain & (mem["full"] == EV.YES)
    share = lambda who, x: float(x[who].mean()) if who.any() else None                           # noqa: E731
    pool = bk.pool
    days = np.diff(bk.day_at)[bk.split - 1:bk.t1 + 1]
    return {"funnel": bk.funnel, "arms": arms, "pullbacks": pbs, "balance": balance,
            "later_sessions": bk.last - bk.split + 1, "earlier_sessions": bk.split - bk.span0,
            "cohort_names_a_day_later": float(np.median(days)),
            "no_industry_share": float((pool["grp"] < 0).mean()) if pool["grp"].size else None,
            "adr_share": float(pool["adr"].mean()) if pool["adr"].size else None,
            "unfiled_x2_later": int(pool["x2"][bk.x["row"][plain]].sum()),
            "gives_the_pullback_later": {"x930": share(plain, mem["pb"] == EV.YES), "full": share(full, mem["pb"] == EV.YES)},
            "ema30_over_sma50_later": {"x930": share(plain, bk.x["stack"] == 1), "full": share(full, bk.x["stack"] == 1)}}


def size(cache, out, stride=None):
    out = Path(out)
    if stride:
        out = out / "smoke"
    else:
        _new_deviation(out)
    t = time.time()
    code = {k: sha256(p) for k, p in frozen_code().items()}
    inp = EV.Inputs(cache, PKG / "groups.json")
    bk = EV.build(inp, stride=stride, log=say)
    say(f"signals built in {time.time() - t:.0f} s")
    cuts = EV.cutpoints(bk)
    write_json(out / "cutpoints.json", cuts)
    cuts = read_json(out / "cutpoints.json")                          # what every later stage will read
    got = sizing(bk, cuts, log=say)
    got.update({"stride": stride, "cutpoints": cuts, "cutpoints_sha256": sha256(out / "cutpoints.json"), "code": code,
                "seconds": round(time.time() - t, 1), "written_at": datetime.now(ET).isoformat(timespec="seconds")})
    write_json(out / "sizing.json", got)
    from . import report as R
    write_text(out / "sizing.md", R.sizing_md(read_json(out / "sizing.json")))
    if "studies.st_cross.outcomes" in sys.modules:
        raise Stop(7, "`size` loaded the outcomes module")
    say(f"size done in {time.time() - t:.0f} s: {out / 'sizing.md'}")


# ── events ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def match_rows(name) -> tuple:
    """Every match row for the four sets a verdict or a side arm reads; the pullback side sets take the main one."""
    return K.MATCH_ROWS if name in ("x930", "x921", "pb", "full_pb") else ("main",)


def events(cache, out, frozen):
    out, t = Path(out), time.time()
    cuts = read_json(out / "cutpoints.json")
    bk = EV.build(EV.Inputs(cache, PKG / "groups.json"), log=say)
    mem = EV.members(bk, cuts)
    sig = EV.signals(bk, mem)
    ctrl = C.match_all(bk, sig, cuts, rows_of=match_rows, log=say)
    flat = {f"pool.{k}": v for k, v in bk.pool.items()}
    flat.update({f"x.{k}": v for k, v in bk.x.items()})
    flat.update({f"mem.{k}": v for k, v in mem.items()})
    flat.update({f"touch.{v}": d["touch"] for v, d in bk.pb.items()})
    for a, s in sig.items():
        flat[f"sig.{a}.row"], flat[f"sig.{a}.cross"] = s["row"], s["cross"]
    flat.update({f"ctrl.{s}.{r}": x for s, rows in ctrl.items() for r, x in rows.items()})
    flat["names"], flat["day_at"] = bk.names, bk.day_at
    work = out / WORK
    work.mkdir(parents=True, exist_ok=True)
    np.savez(work / "events.part.npz", **flat)
    (work / "events.part.npz").replace(work / "events.npz")
    write_json(work / "events.json", {"sets": {a: s["set"] for a, s in sig.items()}, "symbols": bk.symbols,
                                      "funnel": bk.funnel, "group_codes": bk.group_codes, "t0": bk.t0, "t1": bk.t1,
                                      "span0": bk.span0, "split": bk.split, "last": bk.last, "N": bk.N, "M": bk.M,
                                      "frozen_at": frozen["frozen_at"], "npz_sha256": sha256(work / "events.npz")})
    say(f"events done in {time.time() - t:.0f} s: {len(bk.facts)} crosses")


def load_events(out, frozen):
    work = Path(out) / WORK
    meta = read_json(work / "events.json")
    if not meta or not (work / "events.npz").exists():
        raise Stop(6, "run `events` first")
    if meta["frozen_at"] != frozen["frozen_at"] or meta["npz_sha256"] != sha256(work / "events.npz"):
        raise Stop(7, "events.npz was not written under this freeze: run `events` again")
    bk = EV.Book()
    for k in ("symbols", "funnel", "group_codes", "t0", "t1", "span0", "split", "last", "N", "M"):
        setattr(bk, k, meta[k])
    parts = {"pool": {}, "x": {}, "mem": {}, "touch": {}, "sig": {}, "ctrl": {}}
    with np.load(work / "events.npz") as z:
        for key in z.files:
            if "." not in key:
                setattr(bk, key, z[key])
                continue
            head, rest = key.split(".", 1)
            if head in ("sig", "ctrl"):
                a, b = rest.split(".")
                parts[head].setdefault(a, {})[b] = z[key]
            else:
                parts[head][rest] = z[key]
    bk.pool, bk.x, bk.touch = parts["pool"], parts["x"], parts["touch"]
    for a, s in parts["sig"].items():
        s["set"] = meta["sets"][a]
    return bk, parts["mem"], parts["sig"], parts["ctrl"]


# ── analyze ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def limits() -> dict:
    return {"glitch_share": V.GLITCH_MAX_SHARE, "min_n": V.MIN_BUCKET_N, "min_clusters": V.MIN_CLUSTERS,
            "beat": V.PLACEBO_BEAT_SHARE}


def outcome_tables(cache, bk, horizons) -> dict:
    from . import outcomes as O
    inp = EV.Inputs(cache, PKG / "groups.json")
    panel = {f: np.asarray(inp.panel[f][bk.names]) for f in ("o", "h", "l", "c")}
    panel["sessions"] = inp.sessions
    fin = np.isfinite(panel["c"])
    last = np.where(fin.any(axis=1), panel["c"].shape[1] - 1 - np.argmax(fin[:, ::-1], axis=1), -1)
    del fin
    table = O.SplitTable(inp.sessions, {m: inp.splits[s] for m, s in enumerate(bk.symbols) if inp.splits.get(s)})
    out = {}
    for h in horizons:
        out[h] = O.of_pool(panel, np.arange(bk.M), bk.pool["m"], bk.day_at, bk.t0, bk.t1, h, table, last, K.RULES)
        say(f"outcomes: {h} sessions, {int(out[h]['ok'].sum())} name-days")
    return out


def _table(cx, arm, h, row="main", mask=None, gone=False):
    """The trades of one arm, optionally under a filter on its signals. Filter first, then thin (critique C6)."""
    r = cx.sig[arm]["row"]
    c = C.lookup(cx.sig, cx.ctrl, arm, row)
    if mask is not None:
        r, c = r[mask], c[mask]
    return S.trades(cx, r, c, h, gone)


def _balance(cx, T):
    b = C.balance(cx.pool, T["row"], T["ctrl"])
    b.update({"vanished": S._mean(T["vanished"]), "ctrl_vanished": T["ctrl_vanished"], "no_word": C.balance_fails(b)})
    return b


def _robust_tables(cx, arm, h, rows) -> dict:
    p, r = cx.pool, cx.sig[arm]["row"]
    make = {"vanish_m100": lambda: _table(cx, arm, h, gone=True)["later"],
            "above": lambda: _table(cx, arm, h, "above")["later"],
            "ge20m": lambda: _table(cx, arm, h, "ge20m", mask=p["ge20m"][r])["later"],
            "no_fin": lambda: _table(cx, arm, h, "no_fin", mask=~p["fin"][r])["later"]}
    return {k: make[k]() for k in rows}


def cells(cx, *, arms, horizons, primary, level_primary, level_others, robust) -> list:
    """Every arm × hold. No default for the holds, the levels or the robust list (critique C14)."""
    from . import verdict as W
    out = []
    for arm in arms:
        for h in horizons:
            T = _table(cx, arm, h)
            level = level_primary if (arm, h) == primary else level_others
            b = S.stat_block(cx, T["later"], level)
            row = {"arm": arm, "h": h, "primary": (arm, h) == primary, "later": b, "balance": _balance(cx, T["later"]),
                   "earlier": S.counts(cx, T["earlier"])}
            row["earlier"].update({"XN": S._mean(T["earlier"]["XN"]), "XG": S._mean(T["earlier"]["XG"]),
                                   "AN": S._mean(T["earlier"]["AN"])})
            row["robust"] = S.robust_rows(cx, _robust_tables(cx, arm, h, robust), robust)
            row["placebo"] = S.placebo_p2(cx, T["later"])
            row["word"], row["why"] = W.word(b, balance_fails=row["balance"]["no_word"], robust=row["robust"],
                                             placebo=row["placebo"], earlier=row["earlier"], limits=limits())
            row["reads"] = W.sentence(row["word"], row["why"], b.get("realised_size"))
            out.append(row)
            say(f"cell {arm} {h}: {b['trades']} trades")
    return out


def family_b(cx, *, split_rows, between, horizons, level) -> list:
    from . import verdict as W
    out = []

    def add(name, h, a, b):
        later, earlier = (S.difference(cx, a[q], b[q], level) for q in ("later", "earlier"))
        fails = [f"{side}: {w}" for side, T in (("first", a["later"]), ("second", b["later"])) for w in _balance(cx, T)["no_word"]]
        word, why = W.family_word(later, balance_fails=fails, earlier=earlier, limits=limits())
        out.append({"row": name, "h": h, "later": later, "earlier": earlier, "word": word, "why": why,
                    "reads": W.sentence(word, why, later.get("realised_size"))})

    for h in horizons:
        base = _table(cx, "x930", h)                                  # thinned once; the same trades are then split
        cross_of = np.full(cx.pool["m"].size, -1, dtype=np.int64)
        cross_of[cx.sig["x930"]["row"]] = cx.sig["x930"]["cross"]
        for f in split_rows:
            side = {q: cx.mem[f][cross_of[T["row"]]] for q, T in base.items()}
            add(f"{f}: pass - fail inside x930", h, {q: S.subset(T, side[q] == EV.YES) for q, T in base.items()},
                {q: S.subset(T, side[q] == EV.NO) for q, T in base.items()})
        for a, b in between:
            add(f"{a} - {b}", h, _table(cx, a, h), _table(cx, b, h))
        say(f"family B: {h} sessions")
    return out


def _side(cx, name, arm, T) -> dict:
    hit = np.isfinite(T["XN"])
    xn, xg = cx.boot([T["XN"][hit], T["XG"][hit]], T["j"][hit], K.CI_PCT)
    n = int(T["j"].size)
    return {"row": name, "arm": arm, "h": T["h"], "half": T["half"], "trades": n, "matched": int(hit.sum()), "XN": xn, "XG": xg,
            "AN_mean": S._mean(T["AN"]), "win_rate": float((T["AN"] > 0).mean()) if n else None,
            "touch10_rate": float(T["touch10"].mean()) if n else None,
            "std_diff": C.balance(cx.pool, T["row"], T["ctrl"])["std_diff"]}


def side_rows(cx, *, horizons) -> list:
    """Labelled rows, no word (spec §3.2, §3.4, §3.5). 95% intervals by date, not corrected for the number of rows."""
    out, p = [], cx.pool
    for h in horizons:
        for f in K.SIDE_FILTERS + ("x921_full",):
            out.append(_side(cx, f, "x921" if f == "x921_full" else "x930", _table(cx, f, h)["later"]))
        for v in K.PB_SIDE:
            out.append(_side(cx, v, "x930", _table(cx, v, h)["later"]))
            out.append(_side(cx, v, "full", _table(cx, v.replace("pb", "full_pb", 1), h)["later"]))
        for arm in K.SIDE_ARMS:
            r = cx.sig[arm]["row"]
            masks = {"under_252_bars": p["k"][r] < K.UNDER_BARS, "no_unfiled_x2": ~p["x2"][r], "adr_only": p["adr"][r]}
            for name, m in masks.items():
                out.append(_side(cx, name, arm, _table(cx, arm, h, mask=m)["later"]))
            for name in ("match_bin", "match5", "match_ind"):
                out.append(_side(cx, name, arm, _table(cx, arm, h, name)["later"]))
            wide = _robust_tables(cx, arm, h, ("above", "ge20m", "no_fin"))
            out += [_side(cx, name, arm, T) for name, T in wide.items()]
            year = cx.year_of[p["t"][r].astype(np.int64) + 1]
            for y in np.unique(year).tolist():
                for T in _table(cx, arm, h, mask=year == y).values():
                    if T["j"].size:
                        out.append(_side(cx, f"year {y}", arm, T))
        say(f"side rows: {h} sessions")
    return out


def headline_rows(cx, bk, inp_iso, arm, h) -> list:
    """Every later-half trade of the primary cell, with its controls, for the hand audit."""
    T = _table(cx, arm, h)["later"]
    cross = np.full(cx.pool["m"].size, -1, dtype=np.int64)
    cross[cx.sig[arm]["row"]] = cx.sig[arm]["cross"]
    out = []
    for i, r in enumerate(T["row"].tolist()):
        x = int(cross[r])
        out.append({"symbol": bk.symbols[int(T["m"][i])], "cross_day": inp_iso[int(bk.x["t"][x])],
                    "signal_day": inp_iso[int(T["j"][i]) - 1], "entry_day": inp_iso[int(T["j"][i])],
                    **{k: float(T[k][i]) for k in ("gross", "AN", "XN", "XG", "mae", "mfe")},
                    "vanished": bool(T["vanished"][i]),
                    "controls": [bk.symbols[int(bk.pool["m"][c])] for c in T["ctrl"][i].tolist() if c >= 0]})
    return out


def analyze(cache, out, frozen):
    out, t = Path(out), time.time()
    bk, mem, sig, ctrl = load_events(out, frozen)
    cuts = read_json(out / "cutpoints.json")
    cx = S.Context(bk, sig, ctrl, mem, cuts, outcome_tables(cache, bk, K.HORIZONS), draws=V.BOOT_DRAWS, sets=V.PLACEBO_SETS,
                   seed=K.SEED)
    iso = json.loads((Path(cache) / "panel" / "sessions.json").read_text())
    cx.year_of = np.array([int(d[:4]) for d in iso])
    others = S.bonferroni_level(K.N_OTHER_CELLS)
    primary = (K.PRIMARY_ARM, K.PRIMARY_H)
    res = {"cells": cells(cx, arms=K.ARMS, horizons=K.HORIZONS, primary=primary, level_primary=K.CI_PCT, level_others=others,
                          robust=K.ROBUST_ROWS),
           "family_b": family_b(cx, split_rows=K.FB_SPLIT, between=K.FB_BETWEEN, horizons=K.HORIZONS, level=others),
           "side_rows": side_rows(cx, horizons=K.HORIZONS), "date_shift": []}
    for arm in K.SIDE_ARMS:
        for h in K.HORIZONS:
            res["date_shift"].append({"arm": arm, "h": h, **S.date_shift(cx, _table(cx, arm, h)["later"])})
    rows = headline_rows(cx, bk, iso, *primary)
    pick = np.random.default_rng(K.SEED).permutation(len(rows))[:30]
    write_json(out / "headline_trades.json", rows)
    res.update({"hand_check": [rows[i] for i in sorted(pick.tolist())], "funnel": bk.funnel, "group_codes": bk.group_codes,
                "n_other_cells": K.N_OTHER_CELLS, "frozen_at": frozen["frozen_at"], "seconds": round(time.time() - t, 1),
                "level_primary": K.CI_PCT, "level_others": others})
    write_json(out / "results.json", res)
    say(f"analyze done in {time.time() - t:.0f} s")


def report(cache, out, frozen):
    from . import report as R
    out = Path(out)
    res = read_json(out / "results.json")
    if not res:
        raise Stop(6, "run `analyze` first")
    if res["frozen_at"] != frozen["frozen_at"]:
        raise Stop(7, "results.json was not written under this freeze")
    write_text(out / "report.md", R.report_md(res, read_json(out / "sizing.json"), frozen, deviation_lines(out)))
    write_json(out / "measured.json", R.measured(res, frozen))
    say(f"report: {out / 'report.md'}")


# ── command line ──────────────────────────────────────────────────────────────────────────────────────────────────────
def in_session(now) -> bool:
    now = now.astimezone(ET)
    return now.weekday() < 5 and CLOSED[0] <= now.time() < CLOSED[1]


def main(argv=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="st_cross", description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--cache", required=True, help="the insider study's cache folder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stride", type=int, help="size only: every Nth name, into <out>/smoke")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 3 if exc.code else 0
    try:
        if in_session(now or datetime.now(ET)):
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
