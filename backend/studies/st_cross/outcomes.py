"""What a trade made (spec rev 2 §3.4). Entry = the open of session j; exit = the close of session j + h - 1; no stop.

`split_factor`, `cost_side`, `net_of`, `jump_flags` and `hold` are copies of ib_outcomes.py (insider study 2026-12-16) with
every number passed in as `k` (const.RULES; critique C14). `hold_day` is `hold` for many names of one session, in arrays,
equal to it row by row (tested, and against the original in tests_ib/).
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np


def _d(v):
    if v is None:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def split_factor(splits, a, b) -> float:
    """Π split_to / split_from over the splits with a < execution <= b."""
    f = 1.0
    for x in splits or []:
        ex, fr, to = _d(x.get("execution_date")), _num(x.get("split_from")), _num(x.get("split_to"))
        if ex is None or not fr or not to:
            continue
        if a < ex <= b:
            f *= to / fr
    return f


def cost_side(px, line, is_entry, k) -> float:
    """Percent cost of one side: 100 × (cost_bps + slip / px) × m."""
    m = 1.0
    if line == "x2u1" and px < k.cost_double_under:
        m = 2.0
    elif line == "stress" and (px < k.cost_double_under or is_entry):
        m = 2.0
    elif line not in k.cost_lines:
        raise ValueError(line)
    return 100.0 * (k.cost_bps + k.slip_usd / px) * m


def net_of(gross, entry, exit_printed, ratio, line, k) -> float:
    return gross - cost_side(entry, line, True, k) - cost_side(exit_printed, line, False, k) * ratio


def jump_flags(closes, dates, splits, k):
    """(glitch, unsplit_watch) over consecutive printed closes with no split on file between them."""
    glitch = unsplit = False
    prev = None
    for c, d in zip(closes, dates):
        if c is None or not math.isfinite(c) or c <= 0:
            continue
        if prev is not None:
            pc, pd = prev
            between = any(pd < _d(x.get("execution_date")) <= d for x in (splits or []) if _d(x.get("execution_date")))
            if not between:
                r = c / pc
                if r >= k.glitch_ratio or r <= 1.0 / k.glitch_ratio:
                    glitch = True
                elif r >= k.unsplit_ratio or r <= 1.0 / k.unsplit_ratio:
                    unsplit = True
        prev = (c, d)
    return glitch, unsplit


def hold(panel, i, j, h, splits, k) -> dict:
    """One trade: panel row i, entry session j, h sessions. Status: ok | no_entry_bar | hold_open."""
    o, hi, lo, c = panel["o"], panel["h"], panel["l"], panel["c"]
    d = panel["sessions"]
    entry = float(o[i, j])
    if not math.isfinite(entry) or entry <= 0:
        return {"status": "no_entry_bar"}
    x = j + h - 1
    if x > len(d) - 1:
        return {"status": "hold_open"}
    win = np.asarray(c[i, j:x + 1], dtype=np.float64)
    ok = np.flatnonzero(np.isfinite(win))
    if ok.size == 0:
        return {"status": "no_entry_bar"}
    xi = j + int(ok[-1])
    early = xi != x
    later = np.asarray(c[i, x + 1:], dtype=np.float64)
    vanished = bool(early and not np.isfinite(later).any())
    exit_printed = float(c[i, xi])
    exit_ = exit_printed * split_factor(splits, d[j], d[xi])
    gross = 100.0 * (exit_ / entry - 1.0)
    lows, highs = [], []
    for t in range(j, xi + 1):
        f = split_factor(splits, d[j], d[t])
        lt, ht = float(lo[i, t]), float(hi[i, t])
        if math.isfinite(lt):
            lows.append(lt * f)
        if math.isfinite(ht):
            highs.append(ht * f)
    mae = 100.0 * (min(lows) / entry - 1.0) if lows else None
    mfe = 100.0 * (max(highs) / entry - 1.0) if highs else None
    j0 = max(0, j - 1)
    closes = [float(v) for v in np.asarray(c[i, j0:xi + 1], dtype=np.float64)]
    glitch, unsplit = jump_flags(closes, d[j0:xi + 1], splits, k)
    ratio = exit_ / entry
    out = {"status": "ok", "entry": entry, "exit_printed": exit_printed, "exit": exit_, "x": xi, "early_exit": early,
           "vanished": vanished, "gross": gross, "mae": mae, "mfe": mfe,
           "touch10": bool(mae is not None and mae <= -k.barrier_pct), "glitch": glitch, "unsplit_watch": unsplit}
    for line in k.cost_lines:
        out[f"net_{line}"] = net_of(gross, entry, exit_printed, ratio, line, k)
    out["bound_gross"] = k.vanish_gross if vanished else gross
    out["bound_net"] = ((k.vanish_gross - cost_side(entry, k.verdict_line, True, k)) if vanished
                        else out[f"net_{k.verdict_line}"])
    return out


# ── many names of one session ─────────────────────────────────────────────────────────────────────────────────────────
class SplitTable:
    """Per panel row with a split on file: the product of the splits up to each session, and how many."""

    def __init__(self, sessions, splits_by_row):
        ords = np.array([d.toordinal() for d in sessions])
        self.at = {}
        fac, cnt = [np.ones(ords.size)], [np.zeros(ords.size, dtype=np.int32)]
        for i, splits in splits_by_row.items():
            f, n = np.ones(ords.size), np.zeros(ords.size, dtype=np.int32)
            for x in splits or []:
                ex, fr, to = _d(x.get("execution_date")), _num(x.get("split_from")), _num(x.get("split_to"))
                if ex is None:
                    continue
                a = int(np.searchsorted(ords, ex.toordinal()))
                n[a:] += 1
                if fr and to:
                    f[a:] *= to / fr
            self.at[i] = len(fac)
            fac.append(f)
            cnt.append(n)
        self.fac, self.cnt = np.array(fac), np.array(cnt)

    def rows(self, idx) -> np.ndarray:
        return np.array([self.at.get(int(i), 0) for i in idx], dtype=np.int64)


FIELDS = ("gross", "net", "stress", "bound_gross", "bound_net", "mae", "mfe")
FLAGS = ("ok", "glitch", "vanished", "early_exit", "touch10", "unsplit_watch")


def hold_day(panel, idx, j, h, table: SplitTable, last_print, k) -> dict:
    """`hold` for panel rows `idx` at one (j, h), as arrays. `last_print` = each panel row's last session with a close.
    `net` = the verdict line. Rows that are not ok are NaN and False."""
    idx = np.asarray(idx, dtype=np.int64)
    n, x = idx.size, j + h - 1
    out = {f: np.full(n, np.nan) for f in FIELDS}
    out.update({f: np.zeros(n, dtype=bool) for f in FLAGS})
    if n == 0 or x > len(panel["sessions"]) - 1:
        return out
    j0 = max(0, j - 1)
    lead = j - j0
    get = lambda f, a: np.asarray(panel[f][idx, a:x + 1], dtype=np.float64)                      # noqa: E731
    entry = np.asarray(panel["o"][idx, j], dtype=np.float64)
    c0 = get("c", j0)
    c, lo, hi = c0[:, lead:], get("l", j), get("h", j)
    fin = np.isfinite(c)
    ok = fin.any(axis=1) & np.isfinite(entry) & (entry > 0)
    last = (h - 1) - np.argmax(fin[:, ::-1], axis=1)                  # where nothing is finite, ok is False
    r = np.arange(n)
    sr = table.rows(idx)
    fac = table.fac[sr][:, j:x + 1] / table.fac[sr, j][:, None]
    within = np.arange(h)[None, :] <= last[:, None]
    with np.errstate(all="ignore"):
        exit_printed = c[r, last]
        ratio = exit_printed * fac[r, last] / entry
        gross = 100.0 * (ratio - 1.0)
        low = np.where(within & np.isfinite(lo), lo * fac, np.inf).min(axis=1)
        high = np.where(within & np.isfinite(hi), hi * fac, -np.inf).max(axis=1)
        mae = np.where(np.isfinite(low), 100.0 * (low / entry - 1.0), np.nan)
        mfe = np.where(np.isfinite(high), 100.0 * (high / entry - 1.0), np.nan)
        side = lambda px: 100.0 * (k.cost_bps + k.slip_usd / px)                                 # noqa: E731
        under_in, under_out = entry < k.cost_double_under, exit_printed < k.cost_double_under
        cost_in, cost_out = side(entry) * np.where(under_in, 2.0, 1.0), side(exit_printed) * np.where(under_out, 2.0, 1.0)
        net, stress = gross - cost_in - cost_out * ratio, gross - side(entry) * 2.0 - cost_out * ratio
        # jumps from the signal close to the exit, printed closes, no split on file between
        cnt = table.cnt[sr][:, j0:x + 1]
        prev, prev_n = np.full(n, np.nan), np.zeros(n, dtype=np.int32)
        glitch, unsplit = np.zeros(n, bool), np.zeros(n, bool)
        for a in range(c0.shape[1]):
            now = c0[:, a]
            here = np.isfinite(now) & (now > 0) & (a <= last + lead)
            q = now / prev
            pair = here & np.isfinite(prev) & (cnt[:, a] == prev_n)
            big = pair & ((q >= k.glitch_ratio) | (q <= 1.0 / k.glitch_ratio))
            glitch |= big
            unsplit |= pair & ~big & ((q >= k.unsplit_ratio) | (q <= 1.0 / k.unsplit_ratio))
            prev, prev_n = np.where(here, now, prev), np.where(here, cnt[:, a], prev_n)
    early = last != h - 1
    vanished = early & (np.asarray(last_print)[idx] <= x)
    vals = {"gross": gross, "net": net, "stress": stress, "mae": mae, "mfe": mfe,
            "bound_gross": np.where(vanished, k.vanish_gross, gross),
            "bound_net": np.where(vanished, k.vanish_gross - cost_in, net)}
    flags = {"glitch": glitch, "vanished": vanished, "early_exit": early, "touch10": np.nan_to_num(mae) <= -k.barrier_pct,
             "unsplit_watch": unsplit}
    for f, v in vals.items():
        out[f][ok] = v[ok]
    for f, v in flags.items():
        out[f][ok] = v[ok]
    out["ok"] = ok
    return out


def of_pool(panel, names, pool_m, day_at, t0, t1, h, table, last_print, k) -> dict:
    """The outcome of every cohort name-day (signal session t, entry t + 1), aligned with the pool rows. float32."""
    P = pool_m.size
    out = {f: np.full(P, np.nan, dtype=np.float32) for f in FIELDS}
    out.update({f: np.zeros(P, dtype=bool) for f in FLAGS})
    for t in range(t0, t1 + 1):
        a, z = int(day_at[t]), int(day_at[t + 1])
        if a == z:
            continue
        got = hold_day(panel, names[pool_m[a:z]], t + 1, h, table, last_print, k)
        for f in out:
            out[f][a:z] = got[f]
    return out
