"""🥇 Luk short research — the side-by-side numbers (spec §3.6, 2026-12-27). Pure: rows in, numbers out. UNMEASURED.

Two blocks that are never subtracted across. "ledger": the ledger's own state and R, through `LL.counts_of`, cut by the
context verdict. "replay": the exit variants on the same saved bars, against `base_replay` (today's exit, replayed).

How a short that is still open counts. A Cell keeps the closed mean and, beside it, the mean with the open ones at their
last known close (`marked_mean` over `n_marked` = closed plus open with a mark). A difference values every pair it can:
both closed → their own R; else both sides at H, the earliest last-seen close among the sides that are not closed (a side
out by H keeps its R). The closed-only difference is served beside it with the pairs it leaves out, never alone: it drops
the shorts that are still working. A pair with a side that cannot be seen to its end is not an open short: it is valued at
the last close both sides saw and counted apart (`n_blind`). `n_acted` says on how many pairs an early cover filled at
all: a difference of zero with none filled compares nothing.

"any_volume" = every required row but the volume one passes, none of them unknown: the claims that fit the context plus
those that only the volume row turned away, so it overlaps "context", "rejected" and "unknown" and is subtracted from
nothing.

What may enter "holdout": exit lines, any claim dated from HOLDOUT_FROM on; every line or difference that reads a
verdict, only claims whose context was recorded at the trigger, on time, under today's context numbers. The rest is
counted by reason. "illustration" is before that date and may use a context rebuilt later. Nothing here is a result.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from chart_maps.gajjala.ledger import _num
from chart_maps.luk import ledger as LL

from . import params as SP
from .costs import _session_of
from .exits import (CLOSED, F_NO_LOW, GAP_COVER, NO_DAILY, NOT_OBSERVABLE, OPEN, SPLIT_OR_SQUEEZE, SPLIT_SEEN, STOP, STOP_GAP,
                    TARGET, TIME_LIMIT)

PARTS = ("illustration", "holdout")
QUALIFIED, REJECTED, UNKNOWN = "qualified", "rejected", "unknown"
RECORDED, REBUILT = "recorded", "rebuilt"
LIQUID = "liquid"                                      # the volume row of the context
LEDGER_CLOSED = ("stopped", LL.EXITS[1])
LEDGER_FILLED = LEDGER_CLOSED + (LL.OPEN,)
NOT_REPLAYED = "not replayed"
CONTEXT_COUNTS = ("n_rebuilt", "n_late", "n_old_rules", "n_unrecorded")
TOO_FEW_TEXT = "too few days: {n} of {need}"
COUNTING_TEXT = "counting: {n} of {need} entry weeks"
WHY_GAP, WHY_UNGRADED = "opened over the stop", "ledger has not graded this session yet"
WHY_NO_BAR, WHY_5M, WHY_OTHER = "no saved bar", "5-minute bars only", "not explained"
OWN_WHYS = (NO_DAILY, SPLIT_OR_SQUEEZE, SPLIT_SEEN)     # bars are saved; the replay's own reason is the answer
PARITY_WHYS = (WHY_GAP, WHY_UNGRADED, WHY_NO_BAR, WHY_5M, WHY_OTHER) + OWN_WHYS
EARLY = (TARGET, GAP_COVER, TIME_LIMIT)                # the covers only a variant has; every other leg is today's exit
_DP = 4                                                # the ledger's own rounding of R
_WHOLE_PCT = 100.0


def _mean(xs: list) -> Optional[float]:
    return round(sum(xs) / len(xs), _DP) if xs else None


def _pct(n: int, of: int) -> Optional[float]:
    return round(_WHOLE_PCT * n / of, 1) if of else None


# ── which rows ───────────────────────────────────────────────────────────────────────────────────────────────────
def filled(rows: list) -> list:
    """The filled claims, one per stock per day (the ledger's own duplicate mark)."""
    return [r for r in rows or [] if not r.get("dup_of") and r["ledger"]["state"] in LEDGER_FILLED]


def part_of(row: dict) -> str:
    return PARTS[1] if str(row["date"])[:10] >= SP.HOLDOUT_FROM else PARTS[0]


def context_gap(row: dict) -> Optional[str]:
    """The one CONTEXT_COUNTS bucket of a row whose context was not recorded on time under today's numbers; None when it
    was."""
    if not row.get("context") or row.get("context_basis") not in (RECORDED, REBUILT):
        return "n_unrecorded"
    if row["context_basis"] == REBUILT:
        return "n_rebuilt"
    if row.get("old_rules"):
        return "n_old_rules"
    return "n_late" if row.get("late") else None


def in_context_lines(row: dict) -> bool:
    """May this row's verdict be read? Holdout: only a context recorded on time. Illustration: a rebuilt or late one too;
    never one judged by older numbers."""
    gap = context_gap(row)
    return gap is None or (part_of(row) == PARTS[0] and gap in ("n_rebuilt", "n_late"))


def _verdict(row: dict) -> Optional[str]:
    return (row.get("context") or {}).get("verdict")


def _is_liquid(row: dict) -> bool:
    return any(c.get("key") == LIQUID and c.get("ok") is True for c in (row.get("context") or {}).get("criteria") or [])


def fits_any_volume(row: dict) -> bool:
    """Does every required row but the volume one pass? A row that is not known does not; no such row at all = no."""
    asked = [c for c in (row.get("context") or {}).get("criteria") or [] if c.get("required") and c.get("key") != LIQUID]
    return bool(asked) and all(c.get("ok") is True for c in asked)


# ── one row's value ──────────────────────────────────────────────────────────────────────────────────────────────
def _after(row: dict, key: str, value: Optional[float]) -> Optional[float]:
    """`value` less the row's fees and assumed slippage in R (spread not included); None when they are not known."""
    c = (row.get("costs") or {}).get(key) or {}
    fees, slip = _num(c.get("fees_r")), _num(c.get("slip_r"))
    return None if value is None or fees is None or slip is None else value - fees - slip


def _ledger_value(row: dict) -> tuple:
    """(state, R) — closed: the stored R; open: the stored mark, None when no session is graded yet."""
    led = row["ledger"]
    if led["state"] in LEDGER_CLOSED:
        return CLOSED, _num(led.get("r"))
    return OPEN, _num(led.get("r_now"))


def _exit(row: dict, key: str) -> dict:
    return (row.get("exits") or {}).get(key) or {"state": NOT_OBSERVABLE, "why": NOT_REPLAYED, "marks": [], "flags": [],
                                                "legs": [], "gross_r": None, "known_through": None, "exit_date": None}


def _last_mark(x: dict) -> Optional[float]:
    return _num(x["marks"][-1][1]) if x.get("marks") else None


def _replay_value(row: dict, key: str) -> tuple:
    x = _exit(row, key)
    return x["state"], _num(x["gross_r"]) if x["state"] == CLOSED else _last_mark(x)


def _value_at(x: dict, day: str) -> Optional[float]:
    """R of one replay at the close of `day`: its own R when out by then, else its last mark by then."""
    if x["state"] == CLOSED and str(x["exit_date"]) <= day:
        return _num(x["gross_r"])
    by = [m for m in x.get("marks") or [] if str(m[0]) <= day]
    return _num(by[-1][1]) if by else None


# ── one cell ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _cell(key: str, n: int, got: list, stops: int) -> dict:
    """`got` = [(state, R, R after costs)] of the closed and open claims of the cell."""
    closed = [(r, a) for st, r, a in got if st == CLOSED and r is not None]
    marked = [r for _st, r, _a in got if r is not None]
    after = [a for _r, a in closed]
    return {"key": key, "n": n, "n_closed": len(closed), "mean": _mean([r for r, _a in closed]),
            "after_mean": None if None in after else _mean(after),
            "win_pct": _pct(sum(1 for r, _a in closed if r > 0), len(closed)), "stop_pct": _pct(stops, len(closed)),
            "n_stopped": stops,
            "n_open": sum(1 for st, _r, _a in got if st == OPEN), "n_marked": len(marked), "marked_mean": _mean(marked)}


def ledger_cell(key: str, rows: list) -> dict:
    """The ledger's own answer over `rows`: every tally and the mean come from `LL.counts_of`."""
    served = [dict(r["ledger"], dup_of=r.get("dup_of")) for r in rows]
    counts, _text = LL.counts_of(served, 0, side=LL.SIDE_SHORT)
    got = [(st, r, _after(row, "ledger", r)) for row in rows for st, r in (_ledger_value(row),)]
    out = _cell(key, counts["filled"], got, counts["stopped"])
    out.update(mean=counts["mean_r_closed"], n_open=counts["open"])
    return out


def replay_cell(key: str, rows: list, exit_key: str) -> dict:
    """One variant over `rows`. A claim that cannot be seen to its end is in `n` and `n_unseen` and in no mean."""
    got = [(st, r, _after(row, exit_key, r)) for row in rows for st, r in (_replay_value(row, exit_key),)
           if st in (CLOSED, OPEN)]
    stops = sum(1 for row in rows if _exit(row, exit_key)["state"] == CLOSED
                and _exit(row, exit_key)["why"] in (STOP, STOP_GAP))
    return dict(_cell(key, len(rows), got, stops), n_unseen=len(rows) - len(got))


# ── the range ────────────────────────────────────────────────────────────────────────────────────────────────────
def _by_date(units: list) -> dict:
    out: dict = {}
    for d, v in units or []:
        v = _num(v)
        if v is not None:
            s = out.setdefault(str(d)[:10], [0.0, 0])
            s[0] += v
            s[1] += 1
    return out


def _band(means, ci_pct: float) -> tuple:
    tail = (_WHOLE_PCT - ci_pct) / 2.0
    return float(np.percentile(means, tail)), float(np.percentile(means, _WHOLE_PCT - tail))


def _resample(dates_n: int, draws: int, seed: int):
    return np.random.default_rng(seed).integers(0, dates_n, size=(int(draws), dates_n))


def block_boot(units: list, *, draws: int = SP.CMP_DRAWS, seed: int = SP.CMP_SEED,
               ci_pct: float = SP.CMP_CI_PCT) -> tuple:
    """(lo, hi) of the mean when whole entry DATES are redrawn: claims of one day move together. `units` = [(date,
    value)]. With one claim a date this is `long_term_list.forward.boot_ci`. (None, None) when empty."""
    by = list(_by_date(units).values())
    if not by:
        return None, None
    s, n = np.array([x[0] for x in by]), np.array([x[1] for x in by], dtype=float)
    idx = _resample(len(by), draws, seed)
    return _band(s[idx].sum(axis=1) / n[idx].sum(axis=1), ci_pct)


def block_boot_diff(a: list, b: list, *, draws: int = SP.CMP_DRAWS, seed: int = SP.CMP_SEED,
                    ci_pct: float = SP.CMP_CI_PCT) -> tuple:
    """(lo, hi) of mean(a) − mean(b) for two arms that share one redraw of the dates. A draw that leaves an arm empty is
    dropped; more of them than the range itself leaves out → (None, None)."""
    da, db = _by_date(a), _by_date(b)
    dates = sorted(set(da) | set(db))
    if not da or not db:
        return None, None
    m = np.array([da.get(d, [0.0, 0]) + db.get(d, [0.0, 0]) for d in dates], dtype=float)
    t = m[_resample(len(dates), draws, seed)].sum(axis=1)
    ok = (t[:, 1] > 0) & (t[:, 3] > 0)
    if 1.0 - ok.mean() > (_WHOLE_PCT - ci_pct) / _WHOLE_PCT:
        return None, None
    t = t[ok]
    return _band(t[:, 0] / t[:, 1] - t[:, 2] / t[:, 3], ci_pct)


# ── differences ──────────────────────────────────────────────────────────────────────────────────────────────────
def _diff(**k) -> dict:
    out = {"mean": None, "after_mean": None, "lo": None, "hi": None, "n": 0, "n_dates": 0, "closed_mean": None,
           "closed_n": 0, "n_base_open": 0, "n_blind": 0, "n_unseen": 0, "n_acted": None, "arms": None, "closed_arms": None}
    out.update(k)
    return out


def _acted(x: dict, by: Optional[str]) -> bool:
    """Did an early cover fill in this replay, by the close of `by` (None = at any time)?"""
    legs = [leg for leg in x.get("legs") or [] if leg.get("why") in EARLY]
    return any(by is None or str(_session_of(leg.get("t"))) <= by for leg in legs)


def paired(rows: list, variant_key: str) -> dict:
    """The variant less `base_replay`, claim by claim, open shorts included. Valued pairs = `closed_n` + `n_base_open`
    (today's exit is still open) + `n_blind` (a side cannot be seen to its end); `n_unseen` = pairs with no value at all;
    `n_acted` = valued pairs in which the variant covered anything early."""
    units, after, closed, base_open, blind, unseen, acted = [], [], [], 0, 0, 0, 0
    for row in rows:
        b, v = _exit(row, SP.EXIT_BASE), _exit(row, variant_key)
        still, h = [x for x in (b, v) if x["state"] != CLOSED], None
        if not still:
            vb, vv = _num(b["gross_r"]), _num(v["gross_r"])
        else:
            seen = [x["known_through"] for x in still]
            h = None if None in seen else min(str(d) for d in seen)
            vb, vv = (None, None) if h is None else (_value_at(b, h), _value_at(v, h))
        if vb is None or vv is None:
            unseen += 1
            continue
        units.append((row["date"], vv - vb))
        acted += _acted(v, h)
        a, c = _after(row, variant_key, vv), _after(row, SP.EXIT_BASE, vb)
        after.append(None if a is None or c is None else a - c)
        if not still:
            closed.append(vv - vb)
        elif b["state"] == OPEN:
            base_open += 1
        else:
            blind += 1
    n_dates = len({d for d, _v in units})
    lo, hi = block_boot(units) if n_dates >= SP.CMP_MIN_DATES else (None, None)
    return _diff(mean=_mean([v for _d, v in units]), after_mean=None if None in after else _mean(after), lo=lo, hi=hi,
                 n=len(units), n_dates=n_dates, closed_mean=_mean(closed), closed_n=len(closed), n_base_open=base_open,
                 n_blind=blind, n_unseen=unseen, n_acted=acted)


def _arm(rows: list, value, cost_key: str) -> dict:
    """One arm of an unpaired difference: [(date, R)] at the last known value, its closed R, what is left out."""
    got = [(row, st, r) for row in rows for st, r in (value(row),)]
    seen = [(row, st, r) for row, st, r in got if r is not None]
    return {"units": [(row["date"], r) for row, _st, r in seen], "after": [_after(row, cost_key, r) for row, _st, r in seen],
            "closed": [r for _row, st, r in seen if st == CLOSED], "open": sum(1 for _r, st, _v in seen if st == OPEN),
            "blind": sum(1 for _r, st, _v in seen if st == NOT_OBSERVABLE), "unseen": len(got) - len(seen)}


def unpaired(a: dict, b: dict) -> dict:
    """mean(a) − mean(b) over two sets of claims, closed at their R and the rest at the last known close. `arms` =
    [n of a, n of b] (one claim can sit in both, so their sum `n` is not a number of shorts), `closed_arms` the same for
    the closed-only means, `n_dates` the arm with fewer entry dates, `n_base_open` / `n_blind` the open / not fully seen
    claims of either arm that the closed-only difference leaves out."""
    ma, mb = _mean([v for _d, v in a["units"]]), _mean([v for _d, v in b["units"]])
    ca, cb = _mean(a["closed"]), _mean(b["closed"])
    aa = None if None in a["after"] else _mean(a["after"])
    ab = None if None in b["after"] else _mean(b["after"])
    n_dates = min(len({d for d, _v in x["units"]}) for x in (a, b))
    lo, hi = block_boot_diff(a["units"], b["units"]) if n_dates >= SP.CMP_MIN_DATES else (None, None)

    def less(x, y):
        return None if x is None or y is None else round(x - y, _DP)
    return _diff(mean=less(ma, mb), after_mean=less(aa, ab), lo=lo, hi=hi, n=len(a["units"]) + len(b["units"]),
                 n_dates=n_dates, closed_mean=less(ca, cb), closed_n=len(a["closed"]) + len(b["closed"]),
                 n_base_open=a["open"] + b["open"], n_blind=a["blind"] + b["blind"], n_unseen=a["unseen"] + b["unseen"],
                 arms=[len(a["units"]), len(b["units"])], closed_arms=[len(a["closed"]), len(b["closed"])])


def placebo(picked: list, pool: list, *, draws: int = SP.CMP_PLACEBO_DRAWS, seed: int = SP.CMP_SEED) -> Optional[dict]:
    """Where the picked claims' mean sits among random picks of as many claims on the same dates, on the ledger's R
    (closed and marked). `pctile` counts ties as half. None when nothing was picked."""
    have, want = {}, {}
    for d, v in picked:
        want[d] = want.get(d, 0) + 1
    for d, v in pool:
        if d in want:
            have.setdefault(d, []).append(v)
    n = sum(want.values())
    if not n:
        return None
    rng = np.random.default_rng(seed)
    total = np.zeros(int(draws))
    for d in sorted(want):
        vals = np.array(have[d], dtype=float)
        order = rng.random((int(draws), vals.size)).argsort(axis=1)[:, :want[d]]
        total += vals[order].sum(axis=1)
    means, seen = total / n, sum(v for _d, v in picked) / n
    tie = np.isclose(means, seen)
    pctile = float((((means < seen) & ~tie).sum() + tie.sum() / 2.0) / means.size * _WHOLE_PCT)
    return {"pctile": round(pctile, 1), "median": round(float(np.median(means)), _DP), "n": n,
            "pool_n": sum(len(v) for v in have.values())}


# ── the blocks ───────────────────────────────────────────────────────────────────────────────────────────────────
def _counts(rows: list, variant_key: str) -> dict:
    unseen: dict = {}
    for row in rows:
        x = _exit(row, variant_key)
        if x["state"] == NOT_OBSERVABLE:
            unseen[x["why"]] = unseen.get(x["why"], 0) + 1
    out = {"n_ungraded": sum(1 for r in rows if not r["ledger"].get("graded")), "n_not_observable": unseen,
           "n_no_target": sum(1 for r in rows if F_NO_LOW in (_exit(r, variant_key).get("flags") or []))}
    gaps = [context_gap(r) for r in rows]
    out.update({k: gaps.count(k) for k in CONTEXT_COUNTS})
    return out


def cells(rows: list, variant_key: str, *, part: str) -> dict:
    """One variant's table for one part. Every line below "today" / "base_replay" / "exit" reads a verdict and so uses
    only the rows `in_context_lines` allows; `diff_both` cuts its own `base_replay` side the same way."""
    if part not in PARTS:
        raise ValueError("no such part: %r" % (part,))
    mine = [r for r in filled(rows) if part_of(r) == part]
    judged = [r for r in mine if in_context_lines(r)]
    by = {v: [r for r in judged if _verdict(r) == v] for v in (QUALIFIED, REJECTED, UNKNOWN)}
    liquid = [r for r in judged if _is_liquid(r)]
    any_volume = [r for r in judged if fits_any_volume(r)]
    fit = _arm(by[QUALIFIED], _ledger_value, "ledger")
    n_dates, n_weeks = len({r["date"] for r in mine}), LL.entry_weeks([dict(r["ledger"], date=r["date"]) for r in mine])
    enough = n_dates >= SP.CMP_MIN_DATES
    note = (TOO_FEW_TEXT.format(n=n_dates, need=SP.CMP_MIN_DATES) if not enough else
            COUNTING_TEXT.format(n=n_weeks, need=SP.CMP_FLOOR_WEEKS) if n_weeks < SP.CMP_FLOOR_WEEKS else None)
    return {
        "ledger": {"today": ledger_cell("today", mine), "liquid_only": ledger_cell("liquid_only", liquid),
                   "context": ledger_cell("context", by[QUALIFIED]), "any_volume": ledger_cell("any_volume", any_volume),
                   "rejected": ledger_cell("rejected", by[REJECTED]), "unknown": ledger_cell("unknown", by[UNKNOWN])},
        "replay": {SP.EXIT_BASE: replay_cell(SP.EXIT_BASE, mine, SP.EXIT_BASE),
                   "exit": replay_cell("exit", mine, variant_key),
                   "both": replay_cell("both", by[QUALIFIED], variant_key)},
        "diff_exit": paired(mine, variant_key),
        "diff_context": unpaired(fit, _arm(by[REJECTED], _ledger_value, "ledger")),
        "diff_beyond_liquid": unpaired(fit, _arm([r for r in by[REJECTED] if _is_liquid(r)], _ledger_value, "ledger")),
        "diff_both": unpaired(_arm(by[QUALIFIED], lambda r: _replay_value(r, variant_key), variant_key),
                              _arm(judged, lambda r: _replay_value(r, SP.EXIT_BASE), SP.EXIT_BASE)),
        "placebo": placebo(fit["units"], _arm(judged, _ledger_value, "ledger")["units"]),
        "counts": _counts(mine, variant_key), "n_dates": n_dates, "n_weeks": n_weeks, "enough": enough, "note": note}


def by_rule(rows: list) -> list:
    """Per required context row: how many filled claims it was asked of, how many failed it, could not be judged by it,
    and failed nothing else. Rows judged by older numbers are left out."""
    out: dict = {}
    for row in filled(rows):
        if not row.get("context") or row.get("old_rules"):
            continue
        failed = row["context"].get("failed") or []
        for c in row["context"].get("criteria") or []:
            if not c.get("required"):
                continue
            x = out.setdefault(c["key"], {"key": c["key"], "label": c.get("label"), "n": 0, "failed": 0, "unknown": 0,
                                          "only_failed": 0, "implied": False})
            x["n"] += 1
            x["failed"] += c.get("ok") is False
            x["unknown"] += c.get("ok") is None
            x["only_failed"] += failed == [c["key"]]
            x["implied"] = x["implied"] or bool(c.get("implied"))
    return list(out.values())


def context_from(rows: list) -> Optional[str]:
    """The first session with a context recorded on time under today's numbers; None while the recorder is off."""
    days = [str(r["date"])[:10] for r in rows or [] if context_gap(r) is None]
    return min(days) if days else None


def compare(rows: list) -> dict:
    """Every variant's Cells for both parts, the failures per rule, and where the context count starts."""
    keys = [v[0] for v in SP.EXIT_VARIANTS if v[0] != SP.EXIT_BASE]
    out = {part: {k: cells(rows, k, part=part) for k in keys} for part in PARTS}
    out["by_rule"] = {part: by_rule([r for r in rows if part_of(r) == part and in_context_lines(r)]) for part in PARTS}
    out["context_from"] = context_from(rows)
    return out


# ── the replay against the ledger ────────────────────────────────────────────────────────────────────────────────
def parity(rows: list) -> list:
    """`base_replay` against the ledger, per filled claim, and why they differ (None = same state, same R)."""
    out = []
    for row in filled(rows):
        x = _exit(row, SP.EXIT_BASE)
        lst, lr = _ledger_value(row)
        rst, rr = _replay_value(row, SP.EXIT_BASE)
        res = {leg.get("res") for leg in x.get("legs") or []}
        same = lst == rst and lr is not None and rr is not None and round(lr, _DP) == round(rr, _DP)
        behind = not row["ledger"].get("graded") or (
            lst == OPEN and str(x.get("exit_date") or x.get("known_through") or "") > str(row["ledger"].get("through_date") or ""))
        why = (None if same else (x["why"] if x.get("why") in OWN_WHYS else WHY_NO_BAR) if rst == NOT_OBSERVABLE
               else WHY_UNGRADED if behind
               else WHY_GAP if x.get("why") == STOP_GAP else WHY_5M if "5m" in res else WHY_OTHER)
        out.append({"id": row["id"], "date": row["date"], "symbol": row["symbol"], "ledger_state": row["ledger"]["state"],
                    "ledger_r": lr, "replay_state": rst, "replay_r": rr, "replay_why": x.get("why"),
                    "diff": None if lr is None or rr is None else round(rr - lr, _DP), "why": why})
    return out


__all__ = ["block_boot", "block_boot_diff", "paired", "unpaired", "placebo", "cells", "by_rule", "compare", "parity",
           "context_from", "context_gap", "in_context_lines", "fits_any_volume", "filled", "part_of", "ledger_cell",
           "replay_cell"]
