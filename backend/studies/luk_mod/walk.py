"""What became of each signal (prereg §3 "state walk", §10 C5 and the last bullets). It READS LATER BARS: descriptive, later
half, no word, and never loaded by `size`.

  early   of every fresh early signal: confirmed on the same bar, confirmed within 5 bars, ended first by a close past both
          lines, or neither; and what waiting for the confirmation cost
  conf    of every fresh confirmed signal, by 5 and by 10 bars: invalidated, expired (gap over 2%), or still valid
"""
from __future__ import annotations

import numpy as np

from . import const as K
from . import events as EV
from . import formula as F

SAME, LATER, ENDED, NEITHER, CUT = "same_bar", "confirmed_later", "invalidated_first", "neither", "too_few_bars"
PAIR = {K.LONG: ("S_bull_early", "S_bull_conf"), K.SHORT: ("S_bear_early", "S_bear_conf")}


def after_early(conf, ended, k, n) -> tuple:
    """(what happened, bar of the confirmation or None) for the early signal at bar k, over the next n bars."""
    if conf[k]:
        return SAME, k
    for b in range(k + 1, min(k + n, conf.size - 1) + 1):
        if ended[b]:
            return ENDED, None
        if conf[b]:
            return LATER, b
    return (NEITHER if k + n < conf.size else CUT), None


def after_conf(ended, wide, k, n) -> str:
    """invalidated | expired | valid after n bars; a close past both lines counts before a wide gap."""
    if k + n >= ended.size:
        return CUT
    if ended[k + 1:k + n + 1].any():
        return "invalidated"
    return "expired" if wide[k + 1:k + n + 1].any() else "valid"


def walks(inp, bk, sig) -> dict:
    """{side: {"early": [...], "conf": {5: counts, 10: counts}}} over the later-half signals. An early entry is (row, state,
    row of the confirmation or -1, close move % while waiting, entry price move % while waiting); both moves are signed so that
    above zero = waiting got a worse price."""
    p = bk.pool
    pos = np.full((bk.M, bk.N), -1, dtype=np.int32)
    pos[p["m"], p["t"]] = np.arange(p["m"].size)
    out = {s: {"early": [], "conf": {n: {} for n in K.WALK_VALID}} for s in PAIR}
    want = {}
    for side, pair in PAIR.items():
        for which, name in zip(("early", "conf"), pair):
            r = sig[name]["row"]
            r = r[p["t"][r].astype(np.int64) + 1 >= bk.split]
            for m, t, row in zip(p["m"][r].tolist(), p["t"][r].tolist(), r.tolist()):
                want.setdefault(m, []).append((t, row, side, which))
    for m, asks in want.items():
        nm = EV.Name(inp, int(bk.names[m]))
        for a, z in nm.runs:
            q = nm.q[a:z]
            mine = [x for x in asks if q[0] <= x[0] <= q[-1]]
            if not mine:
                continue
            c, o = nm.c[a:z], nm.o[a:z]
            st = F.states(F.lines(nm.h[a:z], nm.l[a:z], c))
            wide = st["wide"] == F.YES
            view = {s: (F.invalid(st, s), st[PAIR[s][1]] == F.YES) for s in PAIR}
            entry = lambda k: o[k + 1] if k + 1 < q.size and q[k + 1] == q[k] + 1 else np.nan    # noqa: B023, E731
            for t, row, side, which in mine:
                k = int(np.searchsorted(q, t))
                ended, conf = view[side]
                if which == "conf":
                    for n in K.WALK_VALID:
                        w = after_conf(ended, wide, k, n)
                        box = out[side]["conf"][n]
                        box[w] = box.get(w, 0) + 1
                    continue
                w, b = after_early(conf, ended, k, K.WALK_CONFIRM)
                later = w == LATER
                out[side]["early"].append((row, w, int(pos[m, q[b]]) if later else -1,
                                           side * 100.0 * (c[b] / c[k] - 1.0) if later else np.nan,
                                           side * 100.0 * (entry(b) / entry(k) - 1.0) if later else np.nan))
    return out


def summary(w) -> dict:
    """The printable counts of `walks`."""
    out = {}
    for side, x in w.items():
        states = [e[1] for e in x["early"]]
        cost = np.array([e[3] for e in x["early"]], dtype=float)
        cost = cost[np.isfinite(cost)]
        out[K.SIDE_NAME[side]] = {
            "early_signals": len(states), **{s: states.count(s) for s in (SAME, LATER, ENDED, NEITHER, CUT)},
            "waiting_cost_close_mean": float(cost.mean()) if cost.size else None,
            "waiting_cost_close_median": float(np.median(cost)) if cost.size else None,
            "conf": {str(n): {k: box.get(k, 0) for k in ("invalidated", "expired", "valid", CUT)} for n, box in x["conf"].items()}}
    return out


def paired(cx, w) -> dict:
    """C5, one hold and side: each early signal with a later confirmation, bought on both. Result of the early entry minus the
    result of the confirmed entry, `stop` line, each held h sessions from its own entry. 95% by the early entry's date."""
    o, both = cx.out[cx.h], [e for e in w[cx.side]["early"] if e[1] == LATER]
    rows = np.array([(e[0], e[2]) for e in both], dtype=np.int64).reshape(-1, 2)
    entry = np.array([e[4] for e in both], dtype=float)
    use = cx.usable(cx.h)
    good = (rows[:, 1] >= 0) & use[rows[:, 0]] & use[np.maximum(rows[:, 1], 0)] & np.isfinite(entry)
    a, b = rows[good, 0], rows[good, 1]
    gap = {f: o[f][a].astype(np.float64) - o[f][b].astype(np.float64) for f in ("net", "gross")}
    days = cx.pool["t"][a].astype(np.int64) + 1
    net, gross = cx.boot([gap["net"], gap["gross"]], days, K.CI_PCT)
    mean = lambda x: float(np.mean(x)) if x.size else None                                       # noqa: E731
    return {"h": cx.h, "side": K.SIDE_NAME[cx.side], "episodes": len(both), "both_traded": int(good.sum()),
            "entry_cost_mean": mean(entry[good]), "entry_cost_median": float(np.median(entry[good])) if good.any() else None,
            "early_net": mean(o["net"][a].astype(np.float64)), "conf_net": mean(o["net"][b].astype(np.float64)),
            "net_diff": net, "gross_diff": gross}
