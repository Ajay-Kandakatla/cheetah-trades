"""🏷 GG tape tags — the whole-day pull, the slice sums + the read (spec tapetap rev 2 §3.2, package be-tape-read,
2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it" — then "May be add tags"; his pick the same
day: "🅿️ now, tape on tap".

WHAT IT IS. The tape is read ON TAP for ONE name: `read_day` = ONE whole-day pull of the house fetch the Tape tab uses
(`pull_day` — trades only, the Tape tab's own day windows; the only pull in this module) → per-5-minute-bucket SUMS
taken slice by slice (`sum_day` → `sum_hop`: the 🚦 QQQ-flow summer `qqq_flow.side_and_sum`, plus the off-exchange /
retail / burst counters below) → the compact read (`read_of`). Every rule is the house engine's, reused by name: the
prints view `tape.split_by_kind`, the tick rule carried across slices `qqq_flow.tick_sides_carry`, venues
`darkpool.split_venues`, retail prints `retail.identify`, bursts `tape.find_bursts`, the session / last-30-min words
`qqq_flow._sym_row` + `qqq_flow._control`.

TICK RULE ONLY: no NBBO is pulled (`quotes=None` → the tick rule in every bucket), so the read never surfaces
`method` / `coverage_pct` (the q-counters are dropped from KEEP).

The late window is the 🚦 5-minute-bucket twin (buckets ≥ as_of − tape.LATE_WINDOW_MIN, qqq_flow.py:895), NOT the
Tape tab's last-print window (tape.py:410-412). No "check 3" is computed here — orderflow.signals is never imported.

Bursts are found PER 5-MINUTE BUCKET: `tape.find_bursts` keeps `.head(BURSTS_MAX)` per call, so one call per bucket
makes the cap identical whatever the slice length.

A failed pull never becomes a read: `read_day` answers state "failed" with the fault word, never "no_prints".

INFO ONLY — never a filter, sort, gate, push, alert, lane or Auto-Pilot input. 🔴 Outside GG. UNMEASURED.
"""
from __future__ import annotations

import logging
from typing import Optional

from orderflow import darkpool as DP
from orderflow import qqq_flow as QF
from orderflow import retail as RT
from orderflow import tape as TP

from . import constants as C

log = logging.getLogger("chart_maps.gg_tags.tape_read")

KEEP = ("bs", "ss", "zs", "bu", "su", "zu", "n", "vs", "pv", "kn", "kbu", "ksu", "kzu")   # QF.SUM_FIELDS minus qn/qq/qm/qu
EXTRA = ("ds", "ts", "rs", "rn", "ub", "us")          # dark sh, venue-total sh, retail sh, retail prints, buy/sell bursts
FAULTS = ("rate_limited", "truncated", "error", "bad")
STATES = ("ok", "behind", "no_prints", "thin", "bad")
LATE_BASIS = "5-minute buckets"


def target_m(now_et) -> int:
    """QF._min(QF.target_hm(now_et)) — floor(now − settle) to the 5-minute bucket, clipped to the tape day."""
    return QF._min(QF.target_hm(now_et))


DAY_STATES = ("ok", "no_prints", "thin", "failed")


# ── the whole-day pull (TRADES ONLY — the Tape tab's own day windows) ────────
def pull_day(sym, day, end_m: int, *, fetch=None) -> dict:
    """{"ok", "why", "trades"} for [QF.TAPE_OPEN, end_m). ONE call of the house fetch the Tape tab uses:
    reader(sym, QF._as_date(day), max_429=C.MAX_429, end_hm=QF._hm(QF._min(end_m))) — NO start_hm, NO edges, so the
    day is cut by massive_pages.WINDOW_EDGES_ET read at call time (the Tape tab's windows). Trades only, no NBBO.
    reader = fetch if given else TP.fetch_trades looked up at CALL time.
      None + TP.last_fetch_failed()  → ok False, why = TP.last_fetch_fault() or FAULTS[2]   (a refused connection lands here)
      None otherwise                 → ok True, trades None                                  (no prints)
      frame.attrs["truncated"]       → ok False, why FAULTS[1]                               (never a partial read)
      an Exception                   → ok False, why FAULTS[2], ONE log line with the type name
    Never raises an Exception (a BaseException passes through)."""
    out = {"ok": False, "why": None, "trades": None}
    try:
        reader = fetch if fetch is not None else TP.fetch_trades
        t = reader(sym, QF._as_date(day), max_429=C.MAX_429, end_hm=QF._hm(QF._min(end_m)))
        if t is None:
            if TP.last_fetch_failed():
                out["why"] = TP.last_fetch_fault() or FAULTS[2]
                return out
            out["ok"] = True
            return out
        if t.attrs.get("truncated"):
            out["why"] = FAULTS[1]
            return out
    except Exception as exc:                                     # noqa: BLE001
        log.warning("gg tape tags: %s whole-day trades failed: %s", sym, type(exc).__name__)
        out["why"] = FAULTS[2]
        return out
    out["trades"] = t
    out["ok"] = True
    return out


# ── one slice's sums (PURE, path-independent) ────────────────────────────────
def _clean_burst(b: dict) -> dict:
    return {k: (QF._clean(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in b.items()}


def sum_hop(trades, carry, day) -> tuple:
    """({"HHMM": row}, new_carry, bursts). PURE and PATH-INDEPENDENT: the same prints cut into slices at any 5-minute
    edges, carried, give identical rows. Raises ValueError on any non-finite value (nothing non-finite is kept)."""
    import numpy as np

    sums, new_carry = QF.side_and_sum(trades, None, carry, day)      # quotes=None → the tick rule in every bucket
    if not sums:
        return {}, new_carry, []
    views = TP.split_by_kind(trades)
    flow, vol = views["flow"], views["volume"]
    fkeys = np.array(QF._bucket_keys(flow.index), dtype=object)
    vkeys = np.array(QF._bucket_keys(vol.index), dtype=object)
    prices = [float(x) for x in flow["price"].tolist()]
    sides = np.array(QF.tick_sides_carry(prices, carry), dtype=int)  # the carry crosses slices

    rows: dict = {}
    bursts: list = []
    for k in sorted(sums):
        src = sums[k]
        row = {f: src.get(f, 0) for f in KEEP}
        if src.get("px") is not None:
            row["px"] = src["px"]
        fm = fkeys == k
        flow_b = flow[fm]
        vol_b = vol[vkeys == k]
        v = DP.split_venues(vol_b)
        r = RT.identify(flow_b, None)
        row["ds"], row["ts"] = v["dark_shares"], v["total_shares"]
        row["rs"], row["rn"] = r["retail_shares"], r["retail_trades"]
        row["ub"] = row["us"] = 0
        if len(flow_b):
            row["lo"] = float(flow_b["price"].min())
        if len(flow_b) >= TP.BURST_MIN_TRADES:
            sided = flow_b.copy()
            sided["side"] = sides[fm]
            for b in TP.find_bursts(sided):
                if b["side"] == "buy":
                    row["ub"] += 1
                else:
                    row["us"] += 1
                bursts.append(_clean_burst(b))
        rows[k] = {f: QF._clean(val) for f, val in row.items()}
    bursts.sort(key=lambda b: (b["date_et"], b["time_et"]))
    return rows, new_carry, bursts


def sum_day(trades, day, end_m: int) -> tuple:
    """(rows, bursts) for the pulled frame: cut at every QF.HOP_MAX_MIN minutes from QF.TAPE_OPEN to end_m (ET
    minute of day of the index, the QF._has_prints_in conversion), each slice through sum_hop with the tick carry
    of the slice before; rows merged, bursts concatenated in time order and cut to the last TP.BURSTS_MAX.
    Identical rows to ONE sum_hop(trades, None, day) (path independence) at 1/N of the mask cost (F12).
    None / empty frame → ({}, []). ValueError (non-finite) propagates."""
    if trades is None or not len(trades):
        return {}, []
    idx = trades.index
    idx = idx.tz_convert(QF.ET) if idx.tz is not None else idx.tz_localize("UTC").tz_convert(QF.ET)
    mins = idx.hour * 60 + idx.minute                             # the QF._has_prints_in conversion
    lo, end = QF._min(QF.TAPE_OPEN), QF._min(end_m)
    rows: dict = {}
    bursts: list = []
    carry = None
    while lo < end:
        hi = min(end, lo + QF.HOP_MAX_MIN)
        part = trades[(mins >= lo) & (mins < hi)]
        if len(part):
            got, carry, bl = sum_hop(part, carry, day)
            rows.update(got)
            bursts.extend(bl)
        lo = hi
    return rows, bursts[-TP.BURSTS_MAX:]


# ── the read (PURE) ──────────────────────────────────────────────────────────
def _f(row: dict, key: str) -> float:
    return float(row.get(key) or 0)


def read_of(sym, doc, as_of_m: int) -> dict:
    """The compact read over the doc's buckets < as_of_m. Numbers + the house words; no formatting."""
    as_of_m = QF._min(as_of_m)
    if doc is None:
        return {"state": STATES[1], "behind_s": None}
    allb = doc.get("b") if isinstance(doc.get("b"), dict) else {}
    held = {k: v for k, v in allb.items() if QF._min(k) < as_of_m}
    if QF._bad(held):
        return {"state": STATES[4], "behind_s": None}
    keep_b = {k: {**{f: v[f] for f in KEEP if f in v}, **({"px": v["px"]} if "px" in v else {})}
              for k, v in held.items()}
    row = QF._sym_row(sym, None, None, None, {"b": keep_b, "cursor": doc.get("cursor")}, as_of_m)
    st = row["state"]
    if st == QF.NAME_STATES[1]:
        return {"state": STATES[1], "behind_s": row["behind_s"]}
    if st in (QF.NAME_STATES[2], QF.NAME_STATES[4]):
        return {"state": STATES[4] if st == QF.NAME_STATES[4] else STATES[1], "behind_s": row["behind_s"]}
    if st == QF.NAME_STATES[3]:
        return {"state": STATES[2]}
    n = int(row["_n"])
    if n < C.MIN_PRINTS:
        return {"state": STATES[3], "n": n}

    late_m = as_of_m - TP.LATE_WINDOW_MIN
    bs = ss = delta = late_delta = 0.0
    ds = ts = rs = rn = ub = us = 0.0
    lows = []
    for k in sorted(held):
        b = held[k]
        bs += _f(b, "bs")
        ss += _f(b, "ss")
        if QF._min(k) >= late_m:
            late_delta += _f(b, "bs") - _f(b, "ss")
        ds += _f(b, "ds")
        ts += _f(b, "ts")
        rs += _f(b, "rs")
        rn += _f(b, "rn")
        ub += _f(b, "ub")
        us += _f(b, "us")
        if b.get("lo") is not None:
            lows.append(float(b["lo"]))
    delta = bs - ss
    ctl = QF._control(delta, late_delta, row["_dp"], n) or {}
    low = min(lows) if lows else None
    under_1 = low is not None and low < C.RETAIL_MIN_PRICE
    blist = doc.get("bursts") if isinstance(doc.get("bursts"), list) else []
    out = {
        "state": STATES[0], "as_of": QF._hm_s(as_of_m), "n": n, "rule": C.RULE,
        "buy_share": QF._r2(100.0 * bs / (bs + ss)) if (bs + ss) > 0 else None,
        "delta_sh": row["delta_sh"], "delta_pct": row["delta_pct"], "volume_sh": row["volume_sh"],
        "late_delta_sh": row["late_delta_sh"],
        "late_basis": LATE_BASIS,
        "word": row["word"],
        "headline": ctl.get("headline"), "detail": ctl.get("detail"),
        "blocks": row["blocks"],
        "dark_pct": round(100.0 * ds / ts, 1) if ts > 0 else None,
        "retail_pct": (round(100.0 * rs / ts, 1) if (ts > 0 and not under_1) else None),
        "retail_prints": int(rn),
        "bursts": {"buy": int(ub), "sell": int(us), "last": blist[-1] if blist else None},
        "price": row["price"], "low": low,
    }
    if under_1:
        out["retail_why"] = "under_1"
    return out


# ── ONE name's read, on tap ──────────────────────────────────────────────────
def read_day(sym, day, end_m: int, *, fetch=None) -> dict:
    """ONE name's read of [QF.TAPE_OPEN, end_m), never raising an Exception:
      pull_day not ok                      → {"state": "failed", "why": <fault word>}
      sum_day raises ValueError            → {"state": "failed", "why": FAULTS[3]}          ("bad")
      any other Exception in sum / read    → {"state": "failed", "why": FAULTS[2]} + ONE log line (type name)
      r = read_of(sym, {"b": rows, "cursor": QF._hm_s(end_m), "bursts": bursts}, end_m)
      r["state"] in (STATES[1], STATES[4]) → {"state": "failed", "why": FAULTS[3]}          (behind cannot happen; bad)
      else r                               → state "ok" | "no_prints" | "thin" exactly as read_of returns it."""
    pulled = pull_day(sym, day, end_m, fetch=fetch)
    if not pulled["ok"]:
        return {"state": DAY_STATES[3], "why": pulled["why"]}
    try:
        try:
            rows, bursts = sum_day(pulled["trades"], day, end_m)
        except ValueError:
            return {"state": DAY_STATES[3], "why": FAULTS[3]}
        r = read_of(sym, {"b": rows, "cursor": QF._hm_s(end_m), "bursts": bursts}, end_m)
    except Exception as exc:                                     # noqa: BLE001
        log.warning("gg tape tags: %s read failed: %s", sym, type(exc).__name__)
        return {"state": DAY_STATES[3], "why": FAULTS[2]}
    if r.get("state") in (STATES[1], STATES[4]):
        return {"state": DAY_STATES[3], "why": FAULTS[3]}
    return r
