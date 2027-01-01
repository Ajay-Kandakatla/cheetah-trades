"""The stages of the high-beta extension (prereg.md, 2027-01-01). Offline: no download, no provider, no database.

    python -B -m studies.luk_mod_hb.run STAGE --out /out [--cache /insider] [--stride N] [--workers N]

  size     cohorts, signals, coverage, balance, detectable sizes. Reads no outcome. Signals must equal the parent's saved table.
  lean     what the test reads on made-up prices. ONCE. Reads no real price. Needs `size`.
  freeze   sha256 of every file, input and version into freeze.json. Needs `size` and `lean`.
  run      outcomes, intervals, words -> results.json, report.md, headline_trades.json, chart_cases.json.

Exit codes: 2 = 09:30-16:05 ET on a weekday; 3 = bad arguments; 5 = `lean` has already run; 6 = an earlier stage or an input is
missing; 7 = a frozen or pinned file, input or version is not the right one, or the signals are not the parent's.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from short_term_cross import vendor as V
from studies.luk_mod import const as PK
from studies.luk_mod import controls as PC
from studies.luk_mod import events as EV
from studies.luk_mod import run as R
from studies.luk_mod import stats as PS
from studies.st_cross import const as B
from studies.st_cross import run as BR
from studies.st_cross import stats as BS

from . import cohort as CO
from . import const as K
from . import lean as L
from . import measure as M

STAGES = ("size", "lean", "freeze", "run")
HERE = Path(__file__).resolve().parent
PARENT_NPZ = Path("/parent/events.npz")
Stop, say, write_json, read_json, sha256 = BR.Stop, BR.say, BR.write_json, BR.read_json, BR.sha256
LEVEL_OTHERS = BS.bonferroni_level(K.N_OTHER_CELLS)
LEAN_WORKERS = 3                                                      # about 2 GB each, in a container of 8


# ── what is pinned and what is frozen ───────────────────────────────────────────────────────────────────────────
def frozen_code() -> dict:
    """{name in freeze.json: path} of every code file a stage may load: the parent's, and this package."""
    return {**R.frozen_code(), **{f"studies/luk_mod_hb/{p.name}": p for p in sorted(HERE.glob("*.py"))}}


def check_parent(out):
    """The parent's code and cut points, byte for byte."""
    cuts = Path(out) / "cutpoints.json"
    if not cuts.is_file():
        raise Stop(6, "cutpoints.json, the parent's, is missing in the output folder")
    now = {k: sha256(p) for k, p in R.frozen_code().items()}
    bad = sorted(k for k in set(now) | set(K.PARENT_SHA) if now.get(k) != K.PARENT_SHA.get(k))
    if sha256(cuts) != K.PARENT_CUTS:
        bad.append("cutpoints.json")
    if bad:
        raise Stop(7, "not the parent's: " + ", ".join(bad))


def primary_row(out) -> str:
    """The row named on the one PRIMARY_ROW line of prereg.md."""
    p = Path(out) / "prereg.md"
    got = re.findall(K.PRIMARY_LINE, p.read_text(encoding="utf-8"), re.M) if p.is_file() else []
    if len(got) != 1:
        raise Stop(6, f"prereg.md must have one line PRIMARY_ROW: H1 or H2; it has {len(got)}")
    return got[0]


def fingerprint(cache, out) -> dict:
    """The parent's fingerprint (its code, prereg.md, run.sh, cutpoints.json, the panel, versions, commit, image), plus this package and
    the two files the freeze speaks from."""
    now = R.fingerprint(cache, out)
    now["files"].update({k: sha256(p) for k, p in frozen_code().items()})
    for f in ("lean.json", "sizing.json"):
        if not (Path(out) / f).exists():
            raise Stop(6, f"{f} is missing in the output folder")
        now["files"][f] = sha256(Path(out) / f)
    return now


def lean_starts(out) -> int:
    """How often `lean` was started, from the launcher's log: time, stage, commit."""
    p = Path(out) / "stages.log"
    lines = [x.split() for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []
    return sum(len(x) >= 2 and x[-2] == "lean" for x in lines)


def held_rows(sizing, lean) -> dict:
    """What is known of H1 and H2 before any outcome: too few trades with a control, or a test that leans. Either takes the word."""
    out = {}
    for row in K.HEADLINES:
        share, x = sizing["headlines"][row.key]["matched_share"], lean["rows"][row.key]
        few = share is None or share < B.MATCHED_MIN
        text = (f"the test leans in this cohort ({x['count']} of {len(lean['seeds'])} random worlds gave a word; random prices read "
                f"{_pct(x['xn'])} ± {_pct(None if x['xn_se'] is None else K.LEAN_SE * x['xn_se'], '')})")
        out[row.key] = {"matched_share": share, "coverage": "under two thirds of trades matched" if few else None,
                        "lean": text if x["no_word"] else None}
    return out


def _pct(x, sign="+"):
    return "n/a" if x is None else f"{x:{sign}.2f}%"


def freeze(cache, out):
    out = Path(out)
    old = BR._new_deviation(out)
    sizing, lean = read_json(out / "sizing.json"), read_json(out / "lean.json")
    if not sizing or sizing.get("stride"):
        raise Stop(6, "run `size` first, on every name")
    if not lean or lean.get("seeds") != list(K.LEAN_SEEDS):
        raise Stop(6, f"run `lean` first: lean.json must hold all {len(K.LEAN_SEEDS)} worlds")
    first = primary_row(out)
    BR._identity()
    now = fingerprint(cache, out)
    if sizing["code"] != {k: now["files"][k] for k in frozen_code()}:
        raise Stop(7, "the code changed since `size`: run `size` again")
    if lean["code"] != {k: now["files"].get(k) for k in L.code_files()}:
        raise Stop(7, "code that `lean` used changed since its one run: the main session decides")
    now.update({"frozen_at": datetime.now(BR.ET).isoformat(timespec="seconds"), "deviations": len(BR.deviation_lines(out)),
                "outcomes_seen": BR.outcomes_seen(out, old), "parent_outcomes_seen": True, "primary_row": first, "lean_starts": lean_starts(out),
                "rows": held_rows(sizing, lean),
                "earlier": (old.get("earlier", []) + [{k: old[k] for k in ("frozen_at", "files", "deviations")}]) if old else []})
    write_json(out / "freeze.json", now)
    say(f"frozen: {len(now['files'])} files, {len(now['inputs'])} inputs, primary {first}")


def check_freeze(cache, out) -> dict:
    frozen = read_json(Path(out) / "freeze.json")
    if not frozen:
        raise Stop(7, "no freeze.json: run `size`, `lean`, then `freeze`")
    bad = BR.mismatches(frozen, fingerprint(cache, out))
    if bad:
        raise Stop(7, "not the frozen study: " + ", ".join(bad))
    say(f"the frozen study: commit {frozen['commit']}, image {frozen['image']}")
    return frozen


def check_closure():
    extra = sorted(BR.loaded_app_files() - set(frozen_code()))
    if extra:
        raise Stop(7, "loaded a file that is not in the freeze: " + ", ".join(extra))


# ── size ────────────────────────────────────────────────────────────────────────────────────────────────────────
def parent_table():
    """The parent's saved signal table: a file (docker makes an empty folder of a path that is not there), and the right one."""
    if not PARENT_NPZ.is_file():
        raise Stop(6, f"{PARENT_NPZ} is not a file: the parent's work/events.npz must be mounted")
    if sha256(PARENT_NPZ) != K.PARENT_EVENTS:
        raise Stop(7, f"{PARENT_NPZ} is not the parent's table")
    return PARENT_NPZ


def differences(bk, path) -> list:
    """The columns and signal lists that are not the parent's. Asked before this study adds its own columns."""
    mine = {**{f"pool.{k}": x for k, x in bk.pool.items()}, **{f"sig.{s}.row": x["row"] for s, x in bk.sig.items()},
            "names": bk.names, "day_at": bk.day_at}
    with np.load(path) as z:
        theirs = {k for k in z.files if not k.startswith("ctrl.")}
        bad = sorted(theirs ^ set(mine))
        return bad + [k for k in sorted(theirs & set(mine)) if not np.array_equal(z[k], mine[k], equal_nan=mine[k].dtype.kind == "f")]


def cohort_facts(bk, of, sessions) -> dict:
    """Cohort sizes, overlap and the top-20% cut. Counts at the close of t; halves and years are those of the entry day."""
    j = bk.pool["t"].astype(np.int64) + 1
    spans = {"earlier": (bk.span0, bk.split), "later": (bk.split, bk.last + 1)}
    halves = {"earlier": j < bk.split, "later": j >= bk.split}

    def a_day(at, half):
        lo, hi = spans[half]
        return float(np.median(np.bincount(j[at & halves[half]], minlength=hi)[lo:hi]))

    def low_mid_high(x):
        x = x[np.isfinite(x)]
        return [float(f(x)) for f in (np.min, np.median, np.max)] if x.size else [None] * 3
    cut = np.concatenate([[np.nan], bk.top_cut])[:bk.N]               # by entry session
    year = np.array([d.year for d in sessions])
    return {"unrated": int(np.isnan(bk.pool["beta"]).sum()), "rated_a_day": {h: a_day(np.isfinite(bk.pool["beta"]), h) for h in halves},
            "sizes": {h: {c: {"name_days": int((m & at).sum()), "share": M.mean(m[at]), "names_a_day": a_day(m, h)} for c, m in of.items()}
                      for h, at in halves.items()},
            "overlap": {h: {a: {b: M.mean(of[b][of[a] & at]) for b in of} for a in of} for h, at in halves.items()},
            "jump252": {h: {c: M.mean(bk.jump252[m & at]) for c, m in of.items()} for h, at in halves.items()},
            "top_cut": {h: low_mid_high(cut[a:z]) for h, (a, z) in spans.items()},
            "top_cut_by_year": {str(y): low_mid_high(cut[year == y]) for y in PK.YEARS}}


def signal_counts(vws) -> dict:
    """{cohort: {arm: signals per half}}: what `run` must find again."""
    out = {}
    for c, vw in vws.items():
        rows = {**{a: vw.sig[a]["row"] for a in K.ARMS}, K.TQ: _flagged(vw, "tq")}
        out[c] = {a: {h: BR._halves(vw, r)[h]["n"] for h in ("earlier", "later")} for a, r in rows.items()}
    return out


def _flagged(vw, flag):
    r = vw.sig[K.BASE]["row"]
    return r[vw.pool[flag][r] == EV.YES]


def _count(vw, cuts, rows, tab, h, side, level) -> list:
    """Coverage and balance of one cell before any outcome, both halves."""
    out, halves, far = [], BR._halves(vw, rows, h), M.equal_stop_pct(vw.pool, cuts, side)
    for half in ("later", "earlier"):
        at = halves[half]["at"]
        r, c = rows[at], tab[at]
        b = PC.balance(vw.pool, r, c)
        out.append({"h": h, "half": half, **b, "names": halves[half]["names"], "dates": halves[half]["dates"], "no_word": PC.balance_fails(b),
                    "beta": CO.gap(vw.pool["beta"], r, c), "stop_pct": CO.gap(far, r, c), "one_control": M.one_control(c),
                    "could_see": M.detectable(b["matched"], c, level, h)})
    return out


def sizing(bk, of, vws, cuts, inp, *, log) -> dict:
    cells, head = [], {}
    for c, vw in vws.items():
        tabs = {"parent": CO.match(vw, cuts, "parent", K.ARMS, log)}
        if c == K.HEAD_COHORT:
            tabs["ret30"] = CO.match(vw, cuts, "ret30", (K.BASE,), log)
            shape = M.shape_figures(bk, of, vw, tabs["parent"][K.BASE]["main"], cuts)
        base = vw.sig[K.BASE]["row"]
        for limit, by_arm in tabs.items():
            lists = {a: (vw.sig[a]["row"], t["main"]) for a, t in by_arm.items()}
            lists[K.TQ] = (_flagged(vw, "tq"), by_arm[K.BASE]["main"][vw.pool["tq"][base] == EV.YES])
            if c == K.HEAD_COHORT and limit == "parent":
                lists[K.TQ20] = (_flagged(vw, "tq20"), by_arm[K.BASE]["main"][vw.pool["tq20"][base] == EV.YES])
            for arm, (rows, tab) in lists.items():
                for h in PK.HORIZONS:
                    row = next((x for x in K.HEADLINES if (x.cohort, x.arm, x.h, x.match) == (c, arm, h, limit)), None)
                    got = _count(vw, cuts, rows, tab, h, PK.ARM[arm].side if arm in PK.ARM else PK.LONG, K.LEVEL_HEADLINE if row else LEVEL_OTHERS)
                    cells += [{"cohort": c, "arm": arm, "match": limit, "headline": row.key if row else None, **x} for x in got]
                    if row:
                        at = BR._halves(vw, rows, h)["later"]["at"]
                        head[row.key] = {**got[0], "label": row.label, "match": limit,
                                         "robust_matched": {r: M.mean((t[at] >= 0).any(axis=1)) for r, t in by_arm[arm].items()}}
        say(f"counted {c}")
    reg = CO.regime(inp)
    days = {"earlier": reg[bk.span0:bk.split], "later": reg[bk.split:bk.last + 1]}
    return {"cohorts": cohort_facts(bk, of, inp.sessions), "signals": signal_counts(vws), "cells": cells, "headlines": head, "shape": shape,
            "regime": {h: {"over": int((x == 1).sum()), "under": int((x == 0).sum()), "unknown": int((x == -1).sum())} for h, x in days.items()},
            "funnel": bk.funnel, "n_other_cells": K.N_OTHER_CELLS, "level_headline": K.LEVEL_HEADLINE, "level_others": LEVEL_OTHERS}


def size(cache, out, stride=None):
    out, t = Path(out), time.time()
    if not stride:
        BR._new_deviation(out)
    saved, code = parent_table(), {k: sha256(p) for k, p in frozen_code().items()}
    cuts, inp = read_json(out / "cutpoints.json"), EV.Inputs(cache, R.PKG / "groups.json")
    bk = EV.build(inp, tau=cuts["tau"], stride=stride, log=say)
    say(f"signals built in {time.time() - t:.0f} s")
    if not stride:
        bad = differences(bk, saved)
        if bad:
            raise Stop(7, "the signals are not the parent's: " + ", ".join(bad))
        say("every column and signal list equals the parent's saved table")
    CO.attach(bk, inp)
    of = CO.masks(bk)
    got = sizing(bk, of, CO.views(bk, of), cuts, inp, log=say)
    got.update({"stride": stride, "same_as_parent": None if stride else True, "code": code, "seconds": round(time.time() - t, 1),
                "written_at": datetime.now(BR.ET).isoformat(timespec="seconds")})
    to = out / "smoke" if stride else out
    write_json(to / "sizing.json", got)
    from . import report as RP
    BR.write_text(to / "sizing.md", RP.sizing_md(read_json(to / "sizing.json")))
    if any(m in sys.modules for m in R.READS_OUTCOMES):
        raise Stop(7, "`size` loaded a module that reads later bars")
    say(f"size done in {time.time() - t:.0f} s: {to / 'sizing.md'}")


def lean(out, workers):
    t = time.time()
    L.run(out, workers)
    from . import report as RP
    BR.write_text(Path(out) / "lean.md", RP.lean_md(read_json(Path(out) / "lean.json")))
    say(f"lean done in {time.time() - t:.0f} s: {Path(out) / 'lean.md'}")


# ── run ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def cell_rows(cx, cohort, arms, primaries, leans, name=None) -> list:
    """The parent's cells of one context at the loaded hold and side, with the columns of prereg §8 and the cell's lean. `name` = what a
    filtered list is called; the parent only knows the list it was cut from."""
    out, same = R.cells(cx, arms=arms, primaries=primaries, level_primary=K.LEVEL_HEADLINE, level_others=LEVEL_OTHERS, robust=PK.robust_rows), cx.on(PK.WORD_LINE)
    for row in out:
        row["own_stop"].pop("note")                                   # the parent's bias figure was measured for other names
        row["more"] = M.more(same, R._table(same, row["arm"])["later"])
        row.update({"cohort": cohort, "match": "parent", "arm": name or row["arm"]})
        row["lean"] = leans.get((cohort, row["arm"], row["h"]))
    return out


SIDE_MATCHES = ("match_bin", "match5", "match_ind")


def side_rows(cx) -> list:
    """Labelled rows of BASE on this context's own controls, no word, 95% by date."""
    same, r, p = cx.on(PK.WORD_LINE), cx.sig[K.BASE]["row"], cx.pool
    tables = {**{n: R._table(same, K.BASE, n) for n in SIDE_MATCHES}, "no_unfiled_x2": R._table(same, K.BASE, mask=~p["x2"][r]),
              "adr_only": R._table(same, K.BASE, mask=p["adr"][r])}
    return [BR._side(same, n, K.BASE, T["later"]) for n, T in tables.items()]


def headline(cx, row, cell, frozen, lean_json) -> dict:
    """H1 or H2 in full, every figure on the context's own controls."""
    from studies.luk_mod import verdict as W
    same, held, lean_ = cx.on(PK.WORD_LINE), frozen["rows"][row.key], lean_json["rows"][row.key]
    T, low = R._table(same, K.BASE)["later"], cx.on(K.WORST_SAME)
    wide = PS.stat_block(same, T, BS.bonferroni_level(K.N_HEADLINES))
    out = {**cell, **row._asdict(), "held": held, "lean": lean_["lines"], "lean_words": {k: lean_[k] for k in ("words", "count", "no_word")},
           "parent_word": [cell["word"], cell["why"]], "split": M.matched_beside_unmatched(same, T), "side_rows": side_rows(cx),
           "stress": {"costs_net": cell["later"].get("stress_mean"), "worst_same": PS.beside(low, R._table(low, K.BASE)["later"]), "worst_own": cell["worst_fill"]},
           "at_98_75": {"level": wide["level"], **{q: wide.get(q) for q in ("XN", "XG", "AN")}}, "date_shift": PS.date_shift(same, T)}
    out["word"], out["why"] = M.headline_word(cell, held, lean_)
    out["reads"] = f"not shown: {out['why']}" if out["why"] == M.NOT_OF_LEAN else W.sentence(out["word"], out["why"], cell["later"].get("realised_size"), cx.side)
    return out


SAME_TRADES = ("trades", "net_mean", "net_median", "r_mean", "r_median", "win_share", "win_r", "loss_r", "stopped_rate", "stress_mean")


def check_same_trades(a, b):
    bad = [k for k in SAME_TRADES if a["later"].get(k) != b["later"].get(k)]
    if bad:
        raise Stop(7, "H1 and H2 are not the same trades: " + ", ".join(bad))


def slices(cxs, side, codes, labels, halves) -> list:
    """Years (both halves joined) or regimes (each half alone) of the arms prereg §8 names, at the loaded hold."""
    out, head = [], cxs[K.HEAD_COHORT]
    if side == PK.ARM[K.BASE].side:
        want = [(K.HEAD_COHORT, K.BASE, "parent", head["parent"]), (K.HEAD_COHORT, K.BASE, "ret30", head["ret30"]),
                (K.HEAD_COHORT, K.TQ, "parent", M.tq_context(head["parent"], head["parent"].pool["tq"]))]
        want += [(c, K.BASE, "parent", group["parent"]) for c, group in cxs.items() if c != K.HEAD_COHORT]
    else:
        want = [(K.HEAD_COHORT, K.BEAR, "parent", head["parent"])]
    for c, arm, limit, cx in want:
        on = cx.on(PK.WORD_LINE)
        got = R._table(on, K.BASE if arm == K.TQ else arm)
        for T in [got[q] for q in halves] if halves else [PS.joined(got)]:
            out += [{"cohort": c, "arm": arm, "match": limit, "h": cx.h, "side": PK.SIDE_NAME[side], **x} for x in M.slice_rows(on, T, codes, labels)]
    return out


def tq20(cx) -> dict:
    """TQ with the slower EMA50 slope, numbers only, and only when the trades are there."""
    on = M.tq_context(cx, cx.pool["tq20"]).on(PK.WORD_LINE)
    T = R._table(on, K.BASE)["later"]
    counts = BS.counts(on, T)
    if not M.enough(counts):
        return {"run": False, "counts": counts}
    return {"run": True, "counts": counts, "row": PS.beside(on, T), "more": M.more(on, T)}


def both_controls(a, b) -> list:
    """Each headline trade once, with the controls of H1 and of H2."""
    keys = ("controls", "XN", "XG")
    if [(x["symbol"], x["entry_day"]) for x in a] != [(x["symbol"], x["entry_day"]) for x in b]:
        raise Stop(7, "H1 and H2 are not the same trades")
    return [{**{k: v for k, v in x.items() if k not in keys}, **{k: {"H1": x[k], "H2": y[k]} for k in keys}} for x, y in zip(a, b)]


def save_cohorts(path, bk, of, vws, cxs):
    """For the auditor: every name-day with its beta, ADR%, flags and cohorts, and the BASE signals and controls as rows of that table."""
    flat = {**{k: bk.pool[k] for k in ("m", "t", "beta", "adr_pct", "tq", "tq20")}, **{f"in.{c}": m for c, m in of.items()}}
    for c, group in cxs.items():
        flat[f"sig.{c}"] = vws[c].rows[vws[c].sig[K.BASE]["row"]]
        for limit, cx in group.items():
            for r, tab in cx.ctrl[K.BASE].items():
                flat[f"ctrl.{c}.{limit}.{r}"] = np.where(tab >= 0, vws[c].rows[np.where(tab >= 0, tab, 0)], -1).astype(np.int32)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path.with_name("cohorts.part.npz"), **flat)
    path.with_name("cohorts.part.npz").replace(path)


def run(cache, out, frozen):
    out, t = Path(out), time.time()
    cuts, sized, lean_json = (read_json(out / f) for f in ("cutpoints.json", "sizing.json", "lean.json"))
    leans = {(c["cohort"], c["arm"], c["h"]): c["lines"] for c in lean_json["cells"]}
    inp = EV.Inputs(cache, R.PKG / "groups.json")
    bk = EV.build(inp, tau=cuts["tau"], log=say)
    CO.attach(bk, inp)
    of = CO.masks(bk)
    vws = CO.views(bk, of)
    if signal_counts(vws) != sized["signals"]:
        raise Stop(7, "the signals are not the ones `size` counted")
    cxs = {c: CO.contexts(vw, cuts, draws=V.BOOT_DRAWS, sets=V.PLACEBO_SETS, relaxed=c == K.HEAD_COHORT, log=say) for c, vw in vws.items()}
    save_cohorts(out / BR.WORK / "cohorts.npz", bk, of, vws, cxs)
    market, facts = R.Market(cache, bk, cuts), cohort_facts(bk, of, inp.sessions)
    years, reg = np.array([d.year for d in inp.sessions]), CO.regime(inp)
    M.let_go(bk, vws)
    got, heads = {k: [] for k in ("cells", "tq_adds", "side_rows", "years", "regimes")}, {}
    for h, side in M.loaded(market, vws, cxs, stress=True):
        arms = tuple(a for a in K.ARMS if PK.ARM[a].side == side)
        for c, group in cxs.items():
            cx, top = group["parent"], [x for x in K.HEADLINES if (x.cohort, x.h, PK.ARM[x.arm].side) == (c, h, side)]
            rows = cell_rows(cx, c, arms, tuple((x.arm, x.h) for x in top if x.match == "parent"), leans)
            if side == PK.ARM[K.BASE].side:
                tq = M.tq_context(cx, cx.pool["tq"])
                rows += cell_rows(tq, c, (K.BASE,), (), leans, name=K.TQ)
                got["tq_adds"].append({"cohort": c, **M.tq_rows(cx, LEVEL_OTHERS), "lean": leans.get((c, L.TQ_ADDS, h))})
            for x in top:
                own = group[x.match]
                cell = next(r for r in rows if r["primary"]) if x.match == "parent" else cell_rows(own, c, (K.BASE,), ((K.BASE, h),), leans)[0]
                heads[x.key] = headline(own, x, cell, frozen, lean_json)
            got["cells"] += [r for r in rows if not r["primary"]]
            say(f"{c}: {h} sessions {PK.SIDE_NAME[side]} done")
        if h == K.HEAD_H:
            got["years"] += slices(cxs, side, years, {y: str(y) for y in PK.YEARS}, None)
            got["regimes"] += slices(cxs, side, reg, {1: "over", 0: "at or under"}, ("earlier", "later"))
            if side == PK.ARM[K.BASE].side:
                head = cxs[K.HEAD_COHORT]
                check_same_trades(heads["H1"], heads["H2"])
                wide = M.tq_context(head["ret30"], head["ret30"].pool["tq"]).on(PK.WORD_LINE)
                got["side_rows"].append({**BR._side(wide, "relaxed match", K.TQ, R._table(wide, K.BASE)["later"]), "cohort": K.HEAD_COHORT, "match": "ret30"})
                slow = tq20(head["parent"])
                mine = M.case_rows(head["parent"], market)
                charts, trades = M.cases(mine), both_controls(mine, M.case_rows(head["ret30"], market))
    at = {(c, a, h): i for i, (c, a, h) in enumerate((c, a, h) for c in K.COHORTS for a in K.ARMS + (K.TQ,) for h in PK.HORIZONS)}
    got["cells"].sort(key=lambda r: at[r["cohort"], r["arm"], r["h"]])
    got["tq_adds"].sort(key=lambda r: (K.COHORTS.index(r["cohort"]), r["h"]))
    pick = sorted(np.random.default_rng(PK.SEED).permutation(len(trades))[:30].tolist())
    write_json(out / "headline_trades.json", trades)
    write_json(out / "chart_cases.json", {
        "what": f"{PK.CHART_CASES} lowest and {PK.CHART_CASES} highest net R and {PK.CHART_CASES} random trades of {K.BASE} in {K.HEAD_COHORT}, later half, equal stops, "
                "matched or not, both stops sane; prices on the share basis of the entry day", "h": K.HEAD_H, "frozen_at": frozen["frozen_at"],
        "floor": {"ranges": K.MIN_STOP_ATR, "usd_over": K.FLOOR_USD, "pct": K.FLOOR_PCT, "kept": charts["kept"], "left_out": charts["left_out"]}, **charts["cases"]})
    write_json(out / "results.json", {
        **got, "headlines": heads, "primary_row": frozen["primary_row"], "cohorts": facts, "tq20": slow,
        "floor": {"kept": charts["kept"], "left_out": charts["left_out"]}, "hand_check": [trades[i] for i in pick], "funnel": bk.funnel,
        "n_other_cells": K.N_OTHER_CELLS, "level_headline": K.LEVEL_HEADLINE, "level_others": LEVEL_OTHERS, "frozen_at": frozen["frozen_at"],
        "seconds": round(time.time() - t, 1)})
    from . import report as RP
    BR.write_text(out / "report.md", RP.report_md(read_json(out / "results.json"), read_json(out / "sizing.json"), lean_json, frozen, BR.deviation_lines(out)))
    say(f"run done in {time.time() - t:.0f} s: {out / 'report.md'}")


# ── command line ────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, now=None) -> int:
    ap = argparse.ArgumentParser(prog="luk_mod_hb", description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", help="the insider study's cache folder; every stage but `lean`")
    ap.add_argument("--stride", type=int, help="size only: every Nth name, into <out>/smoke")
    ap.add_argument("--workers", type=int, help="lean only: worlds at a time")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 3 if exc.code else 0
    try:
        if BR.in_session(now or datetime.now(BR.ET)):
            raise Stop(2, "refused: 09:30-16:05 ET on a weekday")
        if a.stride is not None and (a.stage != "size" or a.stride < 2):
            raise Stop(3, "--stride belongs to `size` and is 2 or more")
        if a.workers is not None and (a.stage != "lean" or a.workers < 1):
            raise Stop(3, "--workers belongs to `lean` and is 1 or more")
        if (a.cache is None) != (a.stage == "lean"):
            raise Stop(3, "--cache belongs to every stage but `lean`")
        check_parent(a.out)
        if a.stage == "size":
            size(a.cache, a.out, a.stride)
        elif a.stage == "lean":
            lean(a.out, a.workers or LEAN_WORKERS)
        elif a.stage == "freeze":
            freeze(a.cache, a.out)
        else:
            run(a.cache, a.out, check_freeze(a.cache, a.out))
        check_closure()
    except Stop as exc:
        say(f"stopped ({exc.code}): {exc.why}")
        return exc.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
