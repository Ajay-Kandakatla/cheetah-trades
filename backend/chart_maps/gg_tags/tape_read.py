"""🏷 GG tape tags — the pure hop + read math (spec tapetags rev 2 §3.2, package be-tape-read, 2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it" — then "May be add tags".

WHAT IT IS. One hop of trade prints → per-5-minute-bucket SUMS (the 🚦 QQQ-flow summer `qqq_flow.side_and_sum`, plus
the off-exchange / retail / burst counters below), and the compact read of a name's stored buckets. Every rule is the
house engine's, reused by name: the prints view `tape.split_by_kind`, the tick rule across hops
`qqq_flow.tick_sides_carry`, venues `darkpool.split_venues`, retail prints `retail.identify`, bursts
`tape.find_bursts`, the session / last-30-min words `qqq_flow._sym_row` + `qqq_flow._control`.

TICK RULE ONLY: no NBBO is pulled (`quotes=None` → the tick rule in every bucket), so the read never surfaces
`method` / `coverage_pct` (the q-counters are dropped from KEEP).

The late window is the 🚦 5-minute-bucket twin (buckets ≥ as_of − tape.LATE_WINDOW_MIN, qqq_flow.py:895), NOT the
Tape tab's last-print window (tape.py:410-412). No "check 3" is computed here — orderflow.signals is never imported.

Bursts are found PER 5-MINUTE BUCKET: `tape.find_bursts` keeps `.head(BURSTS_MAX)` per call, so one call per bucket
makes the cap identical whatever the hop length (a catch-up name and a steady one read the same).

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


# ── one pull (TRADES ONLY — the trades half of QF.pull_hop) ──────────────────
def pull(sym, day, start_m: int, end_m: int, *, fine: bool = False, fetch=None) -> dict:
    """{"ok", "why", "trades", "retried"} for [start_m, end_m). No NBBO (tick rule). The trades half of
    QF.pull_hop, same order, same edges. A hop longer than QF.HOP_MAX_MIN raises ValueError BEFORE any fetch."""
    s, e = QF._min(start_m), QF._min(end_m)
    if e - s > QF.HOP_MAX_MIN:
        raise ValueError(f"hop {QF._hm_s(s)}-{QF._hm_s(e)} spans more than {QF.HOP_MAX_MIN} min")
    reader = fetch if fetch is not None else TP.fetch_trades
    d = QF._as_date(day)
    out = {"ok": False, "why": None, "trades": None, "retried": False}

    def _pull(fine_: bool):
        edges = QF.minute_edges(s, e) if fine_ else QF.bucket_edges(s, e)
        return reader(sym, d, max_429=C.MAX_429, start_hm=QF._hm(s), end_hm=QF._hm(e), edges=edges)

    try:
        t = _pull(fine)
        if t is not None and t.attrs.get("truncated") and not fine:
            out["retried"] = True
            fine = True
            t = _pull(True)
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
        log.warning("gg tape tags: %s trades %s-%s failed: %s", sym, QF._hm_s(s), QF._hm_s(e), type(exc).__name__)
        out["why"] = FAULTS[2]
        return out
    out["trades"] = t
    out["ok"] = True
    return out


# ── one hop's sums (PURE, path-independent) ──────────────────────────────────
def _clean_burst(b: dict) -> dict:
    return {k: (QF._clean(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in b.items()}


def sum_hop(trades, carry, day) -> tuple:
    """({"HHMM": row}, new_carry, bursts). PURE and PATH-INDEPENDENT: the same prints cut into hops at any 5-minute
    edges, carried, give identical rows. Raises ValueError on any non-finite value (nothing non-finite is stored)."""
    import numpy as np

    sums, new_carry = QF.side_and_sum(trades, None, carry, day)      # quotes=None → the tick rule in every bucket
    if not sums:
        return {}, new_carry, []
    views = TP.split_by_kind(trades)
    flow, vol = views["flow"], views["volume"]
    fkeys = np.array(QF._bucket_keys(flow.index), dtype=object)
    vkeys = np.array(QF._bucket_keys(vol.index), dtype=object)
    prices = [float(x) for x in flow["price"].tolist()]
    sides = np.array(QF.tick_sides_carry(prices, carry), dtype=int)  # the carry crosses hops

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
