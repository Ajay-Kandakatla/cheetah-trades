"""What a trade made, long or short, with a stop (prereg §4, §10 C2, C4). Entry = the open of session j = t + 1.

Lines per trade, on the same trades:
  stop       the 5-bar stop: the lowest low (long) or highest high (short) of bars t − 4 … t
  stop_same  a stop at k × A from the entry, k and A known at the close of t
  hold       no stop; out at the close of session j + h − 1
and, where asked for, the stress row `stop_low` (§11): the exits of `stop`, filled at that bar's low (long) or high (short).
A bar that reaches the stop exits at the stop, or at its open when it opens through it. A 5-bar stop at or through the entry,
or under one cent from it, is no trade on any line (status `no_stop`). Everything after the exit bar is not read: a jump or a
vanished name after a stop-out changes nothing (C4).

Costs, splits and the jump rule are yesterday's (`studies.st_cross.outcomes`). `hold` is the rule one trade at a time;
`hold_day` is the same for many names of one session, equal to it row by row (tested).
"""
from __future__ import annotations

import math

import numpy as np

from studies.st_cross import outcomes as BO

from . import const as K

SplitTable, split_factor, cost_side, jump_flags = BO.SplitTable, BO.split_factor, BO.cost_side, BO.jump_flags
CENT = K.MIN_STOP_USD
ROUND = 4                                                             # panel prices are float32: $10.01 − $10.00 is one cent


def far_enough(distance) -> bool:
    return math.isfinite(distance) and float(np.round(distance, ROUND)) >= CENT


def hold(panel, i, j, h, splits, k, *, side, line, stop5, atr, k_same) -> dict:
    """One trade: panel row i, entry session j, h sessions. `stop5` and `atr` in the printed prices of session j − 1.
    Status: ok | no_entry_bar | hold_open | no_stop."""
    d, x = panel["sessions"], j + h - 1
    bar = lambda f, t: float(panel[f][i, t])                                                     # noqa: E731
    entry = bar("o", j)
    if not math.isfinite(entry) or entry <= 0:
        return {"status": "no_entry_bar"}
    if x > len(d) - 1:
        return {"status": "hold_open"}
    closed = [t for t in range(j, x + 1) if math.isfinite(bar("c", t))]
    if not closed:
        return {"status": "no_entry_bar"}
    turn = split_factor(splits, d[j - 1], d[j]) if j else 1.0
    stop, rng = float(stop5) / turn, float(atr) / turn
    if not far_enough(side * (entry - stop)):
        return {"status": "no_stop"}
    if line == "stop_same":
        stop = entry - side * k_same * rng
        if not far_enough(side * (entry - stop)):
            return {"status": "no_stop"}
    last = closed[-1]
    fac = {t: split_factor(splits, d[j], d[t]) for t in range(j, last + 1)}
    against, along = ("l", "h") if side > 0 else ("h", "l")
    out_at, price, stopped = last, None, False
    worst, best, spike = [], [], False
    for t in range(j, last + 1):
        o, c, bad, good = (bar(f, t) * fac[t] for f in ("o", "c", against, along))
        if line != "hold":
            reach = bad if math.isfinite(bad) else (c if math.isfinite(c) else side * math.inf)      # a missing low is read from the close
            if t > j and math.isfinite(o) and side * (o - stop) <= 0:
                out_at, price, stopped = t, o, True
            elif math.isfinite(reach) and side * (reach - stop) <= 0:
                out_at, price, stopped = t, stop, True
        if stopped:
            if line == K.WORST_LINE:
                price = min(price, reach) if side > 0 else max(price, reach)
            worst.append(price)
            if math.isfinite(o):
                best.append(o)                                        # of the exit bar only the open is known to come first
            body = [v for v in (o, c) if math.isfinite(v)]
            if math.isfinite(bad) and body:
                spike = bad < K.SPIKE_LOW * min(body) if side > 0 else bad > K.SPIKE_HIGH * max(body)
            break
        worst += [bad] if math.isfinite(bad) else []
        best += [good] if math.isfinite(good) else []
    printed = price / fac[out_at] if stopped else bar("c", out_at)
    ratio = (price if stopped else printed * fac[out_at]) / entry
    gross = side * 100.0 * (ratio - 1.0)
    j0 = max(0, j - 1)
    glitch, unsplit = jump_flags([bar("c", t) for t in range(j0, out_at + 1)], d[j0:out_at + 1], splits, k)
    later = np.asarray(panel["c"][i, x + 1:], dtype=np.float64)
    early = not stopped and last != x
    vanished = bool(early and not np.isfinite(later).any())
    worst_px = (min(worst) if side > 0 else max(worst)) if worst else None
    best_px = (max(best) if side > 0 else min(best)) if best else None
    move = lambda px: None if px is None else side * 100.0 * (px / entry - 1.0)                  # noqa: E731
    out = {"status": "ok", "entry": entry, "stop": stop, "x": out_at, "held": out_at - j + 1, "stopped": stopped, "spike": spike,
           "exit_printed": printed, "early_exit": early, "vanished": vanished, "gross": gross, "mae": move(worst_px),
           "mfe": move(best_px), "glitch": glitch, "unsplit_watch": unsplit, "risk": 100.0 * side * (entry - stop) / entry,
           "dist_a": side * (entry - stop) / rng if rng > 0 else None}
    out["touch10"] = out["mae"] is not None and out["mae"] <= -k.barrier_pct
    cost_in = cost_side(entry, k.verdict_line, True, k)
    out["net"] = gross - cost_in - cost_side(printed, k.verdict_line, False, k) * ratio
    out["stress"] = gross - cost_side(entry, "stress", True, k) - cost_side(printed, "stress", False, k) * ratio
    gone = vanished and side > 0                                      # C4: the −100% row is for longs
    out["bound_gross"] = k.vanish_gross if gone else gross
    out["bound_net"] = k.vanish_gross - cost_in if gone else out["net"]
    return out


FIELDS = ("gross", "net", "stress", "bound_gross", "bound_net", "mae", "mfe", "risk", "dist_a")
FLAGS = ("ok", "no_stop", "glitch", "vanished", "early_exit", "touch10", "unsplit_watch", "stopped", "spike")


def _blank(n) -> dict:
    return {**{f: np.full(n, np.nan) for f in FIELDS}, **{f: np.zeros(n, dtype=bool) for f in FLAGS},
            "held": np.zeros(n, dtype=np.int16)}


def hold_day(panel, idx, j, h, table: SplitTable, last_print, k, *, side, stop5, atr, k_same, lines=K.LINES) -> dict:
    """{line: arrays} of `hold` for panel rows `idx` at one (j, h). Rows that are not ok are NaN and False, but for `no_stop`."""
    idx = np.asarray(idx, dtype=np.int64)
    n, x = idx.size, j + h - 1
    out = {line: _blank(n) for line in lines}
    if n == 0 or x > len(panel["sessions"]) - 1:
        return out
    j0 = max(0, j - 1)
    lead = j - j0
    get = lambda f, a: np.asarray(panel[f][idx, a:x + 1], dtype=np.float64)                      # noqa: E731
    c0 = get("c", j0)
    c, o, lo, hi = c0[:, lead:], get("o", j), get("l", j), get("h", j)
    entry = o[:, 0]
    fin = np.isfinite(c)
    traded = fin.any(axis=1) & np.isfinite(entry) & (entry > 0)
    last = (h - 1) - np.argmax(fin[:, ::-1], axis=1)                  # where nothing is finite, `traded` is False
    r, days = np.arange(n), np.arange(h)[None, :]
    sr = table.rows(idx)
    fac = table.fac[sr][:, j:x + 1] / table.fac[sr, j][:, None]
    turn = table.fac[sr, j] / table.fac[sr, j0]
    within = days <= last[:, None]
    with np.errstate(all="ignore"):
        op, cl = o * fac, c * fac
        bad, good = (lo * fac, hi * fac) if side > 0 else (hi * fac, lo * fac)
        reach = np.where(np.isfinite(bad), bad, cl)
        stop_5, rng = np.asarray(stop5, dtype=np.float64) / turn, np.asarray(atr, dtype=np.float64) / turn
        enough = lambda s: np.round(side * (entry - s), ROUND) >= CENT                           # noqa: E731
        has5 = np.isfinite(stop_5) & enough(stop_5)
        in_cost = lambda px: 100.0 * (k.cost_bps + k.slip_usd / px)                              # noqa: E731
        # jumps between printed closes with no split on file between them, one column per bar from j0
        cnt = table.cnt[sr][:, j0:x + 1]
        big, mid = np.zeros(c0.shape, bool), np.zeros(c0.shape, bool)
        prev, prev_n = np.full(n, np.nan), np.zeros(n, dtype=np.int32)
        for a in range(c0.shape[1]):
            now = c0[:, a]
            here = np.isfinite(now) & (now > 0)
            q = now / prev
            pair = here & np.isfinite(prev) & (cnt[:, a] == prev_n)
            big[:, a] = pair & ((q >= k.glitch_ratio) | (q <= 1.0 / k.glitch_ratio))
            mid[:, a] = pair & ~big[:, a] & ((q >= k.unsplit_ratio) | (q <= 1.0 / k.unsplit_ratio))
            prev, prev_n = np.where(here, now, prev), np.where(here, cnt[:, a], prev_n)
        for line in lines:
            stop = entry - side * k_same * rng if line == "stop_same" else stop_5
            ok = traded & has5 & (np.isfinite(stop) & enough(stop))
            if line == "hold":
                hit = np.zeros(c.shape, bool)
                through = hit
            else:
                through = np.isfinite(op) & (side * (op - stop[:, None]) <= 0) & within & (days > 0)
                hit = through | (np.isfinite(reach) & (side * (reach - stop[:, None]) <= 0) & within)
            stopped = hit.any(axis=1)
            at = np.where(stopped, np.argmax(hit, axis=1), last)
            price = np.where(through[r, at], op[r, at], stop)
            if line == K.WORST_LINE:
                price = np.fmin(price, reach[r, at]) if side > 0 else np.fmax(price, reach[r, at])
            printed = np.where(stopped, price / fac[r, at], c[r, at])
            ratio = np.where(stopped, price, printed * fac[r, at]) / entry
            gross = side * 100.0 * (ratio - 1.0)
            side_in = in_cost(entry)
            cost_in = side_in * np.where(entry < k.cost_double_under, 2.0, 1.0)
            cost_out = in_cost(printed) * np.where(printed < k.cost_double_under, 2.0, 1.0)
            net = gross - cost_in - cost_out * ratio
            live = days < np.where(stopped, at, last + 1)[:, None]    # the bars read whole; of a stop-out bar only its open
            up, dn = (np.fmax, np.fmin) if side > 0 else (np.fmin, np.fmax)
            skip_w, skip_b = side * np.inf, -side * np.inf
            worst = dn.reduce(np.where(live & np.isfinite(bad), bad, skip_w), axis=1)
            best = up.reduce(np.where(live & np.isfinite(good), good, skip_b), axis=1)
            worst = np.where(stopped, dn(worst, price), worst)
            best = np.where(stopped & np.isfinite(op[r, at]), up(best, op[r, at]), best)
            move = lambda px: np.where(np.isfinite(px), side * 100.0 * (px / entry - 1.0), np.nan)            # noqa: B023, E731
            mae, mfe = move(worst), move(best)
            upto = np.arange(c0.shape[1])[None, :] <= (at + lead)[:, None]
            early = ~stopped & (last != h - 1)
            vanished = early & (np.asarray(last_print)[idx] <= x)
            b_at, o_at, c_at = bad[r, at], op[r, at], cl[r, at]
            spike = stopped & (b_at < K.SPIKE_LOW * np.fmin(o_at, c_at) if side > 0 else b_at > K.SPIKE_HIGH * np.fmax(o_at, c_at))
            gone = vanished if side > 0 else np.zeros(n, bool)
            vals = {"gross": gross, "net": net, "stress": gross - side_in * 2.0 - cost_out * ratio, "mae": mae, "mfe": mfe,
                    "bound_gross": np.where(gone, k.vanish_gross, gross), "bound_net": np.where(gone, k.vanish_gross - cost_in, net),
                    "risk": 100.0 * side * (entry - stop) / entry,
                    "dist_a": np.where(rng > 0, side * (entry - stop) / rng, np.nan),
                    "glitch": (big & upto).any(axis=1), "unsplit_watch": (mid & upto).any(axis=1), "vanished": vanished,
                    "early_exit": early, "touch10": np.nan_to_num(mae) <= -k.barrier_pct, "stopped": stopped, "spike": spike,
                    "held": at + 1}
            for f, v in vals.items():
                out[line][f][ok] = v[ok]
            out[line]["ok"], out[line]["no_stop"] = ok, traded & ~ok
    return out


def of_pool(panel, pool, day_at, t0, t1, h, table, last_print, k, *, side, k_same, lines=K.LINES) -> dict:
    """{line: the outcome of every cohort name-day} (signal session t, entry t + 1), aligned with the pool rows."""
    P = pool["m"].size
    out = {line: {f: (np.full(P, np.nan, dtype=np.float32) if f in FIELDS else np.zeros(P, dtype=np.int8 if f == "held" else bool))
                  for f in FIELDS + FLAGS + ("held",)} for line in lines}
    stop5 = pool["lo5" if side > 0 else "hi5"]
    for t in range(t0, t1 + 1):
        a, z = int(day_at[t]), int(day_at[t + 1])
        if a == z:
            continue
        got = hold_day(panel, pool["m"][a:z], t + 1, h, table, last_print, k, side=side, stop5=stop5[a:z], atr=pool["atr"][a:z],
                       k_same=k_same, lines=lines)
        for line, x in out.items():
            for f in x:
                x[f][a:z] = got[line][f]
    return out
