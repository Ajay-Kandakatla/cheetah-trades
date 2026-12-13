"""🅿️ tag study — daily panel, split factors, forward returns, ring outcomes, hold arms, house costs (design §3.5;
WP-O, 2026-12-13).

No network, no Mongo: every input is a file the earlier stages wrote. `outcomes --check` computes every field and
writes ONLY integer counts (`outcomes_check.json`); the real run refuses before freeze 1 and without
`--prereg-commit`. A unit is never dropped for a missing forward bar (survivorship kept). Research only.
"""
from __future__ import annotations

import os
import pickle
from typing import Optional

import numpy as np
import pandas as pd

from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import runseat as RSEAT

if __package__:
    from . import ptag_cohort as CO
    from . import ptag_const as K
else:                                                       # pragma: no cover — run from /tmp/ptag in the container
    import ptag_cohort as CO
    import ptag_const as K

FATES = ("ok", "stale_mark", "gone")
LD_FIELDS = ("ret_gross", "ret_net", "ret_floor", "runup", "dd", "open_twin")
RING_FIELDS = ("win15", "run_pct", "r_gross", "r_net", "house_net", "stop_out", "room_over_risk", "risk_pct",
               "regrade_equal")
IL = 1 + CO.COLS.index("l")            # the low in a (t, o, h, l, c) minute tuple
HOLD_FIELDS = ("hold_gross", "hold_net", "hold_stop_net", "delta", "sat_through")


# ── the daily panel and the split factor ─────────────────────────────────────────────────────────────────────────
def load_panel(out: str) -> dict:
    """{SYM: {"d": [iso], "o", "h", "l", "c", "v"}} — adjusted to the pull day; one basis for the whole study."""
    d = CO.path(out, "daily")
    panel = {}
    if not os.path.isdir(d):
        return panel
    for f in sorted(os.listdir(d)):
        if f.startswith("_") or not f.endswith(".json"):
            continue
        rec = CO.jload(os.path.join(d, f))
        if isinstance(rec, dict) and rec.get("d"):
            panel[rec.get("symbol") or f[:-len(".json")]] = rec
    return panel


def factor(splits: list, iso: str) -> float:
    """Π over splits with execution_date > iso of split_to / split_from: as-traded price = adjusted × factor."""
    f = 1.0
    for s in splits or []:
        ex = CO.iso_of((s or {}).get("execution_date"))
        fr, to = L._num((s or {}).get("split_from")), L._num((s or {}).get("split_to"))
        if ex is None or not fr or not to or ex <= iso:
            continue
        f *= to / fr
    return f


def net_pct_split(e: float, X: float, x_raw: float) -> float:
    """House costs (0.10% + $0.01 a share, each side) with the exit side priced AS TRADED on the exit day; e, X in
    entry-day units. == DV.net_pct(X, e) when x_raw == X (a test pins it)."""
    def c(p):
        return K.COST_BPS + K.SLIP_USD / p
    return (X * (1 - c(x_raw)) - e * (1 + c(e))) / e * 100


def _row(panel_sym: Optional[dict], iso: Optional[str]) -> Optional[int]:
    if not panel_sym or iso is None:
        return None
    try:
        return panel_sym["d"].index(iso)
    except ValueError:
        return None


# ── list-day forward outcomes ────────────────────────────────────────────────────────────────────────────────────
def forward(panel: dict, splits: dict, sym: str, anchor: str, horizons, last_daily: Optional[str], *, cal: list,
            cidx: dict, open_px: Optional[float] = None) -> dict:
    """{"no_daily_anchor": bool, k: {due, ret_gross, ret_net, ret_floor, runup, dd, peak_day, trough_day, fate,
    open_twin}} from the regular close of `anchor`. Not due → no value (never 0). gone → 0% (main), −100% (floor)."""
    P = panel.get(sym)
    sp = (splits.get(sym) or {}).get("splits") or []
    ia = _row(P, anchor)
    out = {"no_daily_anchor": ia is None}
    for k in horizons:
        ak = CO.add_days(cal, cidx, anchor, k)
        due = ak is not None and last_daily is not None and ak <= last_daily
        rec = {"due": due, "ret_gross": None, "ret_net": None, "ret_floor": None, "runup": None, "dd": None,
               "peak_day": None, "trough_day": None, "fate": None, "open_twin": None}
        if due and ia is not None:
            c0 = float(P["c"][ia])
            win = [i for i, d in enumerate(P["d"]) if anchor < d <= ak]
            after = [i for i, d in enumerate(P["d"]) if d > anchor]
            if not after:
                fate, ck, ex_day = FATES[2], c0, anchor
            elif win and P["d"][win[-1]] == ak:
                fate, ck, ex_day = FATES[0], float(P["c"][win[-1]]), ak
            elif win:
                fate, ck, ex_day = FATES[1], float(P["c"][win[-1]]), P["d"][win[-1]]
            else:
                fate, ck, ex_day = FATES[1], c0, anchor
            fa = factor(sp, anchor)
            rec["fate"] = fate
            if fate == FATES[2]:
                rec.update(ret_gross=0.0, ret_net=0.0, ret_floor=-100.0, runup=0.0, dd=0.0)
            else:
                g = (ck / c0 - 1) * 100
                rec["ret_gross"], rec["ret_floor"] = g, g
                rec["ret_net"] = net_pct_split(c0 * fa, ck * fa, ck * factor(sp, ex_day))
                if win:
                    hs = [float(P["h"][i]) for i in win]
                    ls = [float(P["l"][i]) for i in win]
                    ih, il = int(np.argmax(hs)), int(np.argmin(ls))
                    rec.update(runup=(hs[ih] / c0 - 1) * 100, dd=(ls[il] / c0 - 1) * 100,
                               peak_day=P["d"][win[ih]], trough_day=P["d"][win[il]])
                else:
                    rec.update(runup=0.0, dd=0.0)
                if open_px:
                    rec["open_twin"] = (ck * factor(sp, anchor) / open_px - 1) * 100
        out[k] = rec
    return out


# ── ring outcomes ────────────────────────────────────────────────────────────────────────────────────────────────
def _alert(ring: dict) -> dict:
    return {"id": ring["id"], "date": ring["date"], "symbol": ring["symbol"], "at_utc": CO.aware(ring["at_utc"]),
            "trigger": ring.get("trigger"), "stop": ring.get("stop"), "plan": ring.get("plan")}


def ring_outcome(ring: dict, grade: Optional[dict], bars: list) -> dict:
    """The Track record's stored same-session grade read as R (gross and after house costs) + the +15% run from the
    trigger on the play day. `bars` = tuples (t_utc START, o, h, l, c) of the ring day ∪ the play day."""
    at = CO.aware(ring["at_utc"])
    day = RSEAT.play_day(ring["date"], at)
    w = RSEAT.from_trigger(bars, day, at, ring.get("trigger"))
    trig = L._num(ring.get("trigger"))
    out = {"graded": isinstance(grade, dict) and bool(grade), "split_grade": False, "filled": False,
           "triggered": bool(w["measured"] and trig is not None and w["high_px"] >= trig),
           "win15": (bool(w["passed"]) if w["measured"] else None), "run_pct": w.get("run_pct"),
           "risk_pct": L._num(ring.get("r_pct")), "fill": None, "risk": None, "exit_px": None, "r_gross": None,
           "r_net": None, "house_net": None, "stop_out": None, "outcome": None, "close_pct": None, "fill_t": None,
           "room_over_risk": None, "regrade_equal": None}
    if out["run_pct"] is not None and out["risk_pct"]:
        out["room_over_risk"] = out["run_pct"] / out["risk_pct"]
    g = grade or {}
    if not out["graded"]:
        return out
    if g.get("reason") == "split":
        out["split_grade"] = True
        return out
    out["outcome"] = g.get("outcome")
    out["filled"] = g.get("entry") == "filled"
    if out["filled"]:
        fill, tgt = L._num(g.get("fill_px")), L._num(g.get("target_px"))
        cp = L._num(g.get("close_pct"))
        stop = L._num(ring.get("stop"))
        if fill and tgt and tgt > fill:
            risk = (tgt - fill) / K.R_MULT
            if g.get("outcome") == "win":
                ex = tgt
            elif g.get("outcome") == "loss":
                ex = stop
            else:
                ex = fill * (1 + (cp or 0) / 100)
            if ex:
                hn = DV.net_pct(ex, fill)
                out.update(fill=fill, risk=risk, exit_px=ex, r_gross=(ex - fill) / risk, house_net=hn,
                           r_net=hn / 100 * fill / risk, stop_out=g.get("outcome") == "loss", close_pct=cp,
                           fill_t=g.get("fill_t"))
    try:
        rg = L.grade(_alert(ring), bars, L.session_bounds(ring["date"], at), K.SAME)
        out["regrade_equal"] = (rg.get("entry") == g.get("entry") and rg.get("outcome") == g.get("outcome")
                                and L._num(rg.get("fill_px")) == L._num(g.get("fill_px")))
    except Exception:                                           # noqa: BLE001 — a parity count only
        out["regrade_equal"] = None
    return out


def hold_arms(ring: dict, ro: dict, bars: list, panel: dict, splits: dict, horizons, last_daily: Optional[str], *,
              cal: list, cidx: dict) -> dict:
    """Per k (0 + horizons): hold_gross / hold_net (no stop), hold_stop_net (the card stop kept), delta = hold − house,
    sat_through (the lowest low fill → p_k vs the fill, %). Filled rings only."""
    if not ro.get("filled") or ro.get("fill") is None:
        return {}
    sym, fill, stop = ring["symbol"], ro["fill"], L._num(ring.get("stop"))
    at = CO.aware(ring["at_utc"])
    p = RSEAT.play_day(ring["date"], at).isoformat()
    P = panel.get(sym)
    sp = (splits.get(sym) or {}).get("splits") or []
    ip = _row(P, p)
    fill_t = CO.aware(ro.get("fill_t")) if ro.get("fill_t") else None
    close_u = L._close_utc(L._as_date(p))
    after = [b for b in bars if fill_t is not None and b[0] >= fill_t and CO.iso_of(b[0].astimezone(L.ET)) == p]
    stop_same = bool(stop is not None and any(b[IL] <= stop for b in after if b[0] < close_u))
    min_1m = min((b[IL] for b in after), default=None)
    fp = factor(sp, p)
    out = {}
    for k in (0,) + tuple(horizons):
        pk = CO.add_days(cal, cidx, p, k)
        due = pk is not None and last_daily is not None and pk <= last_daily
        rec = {"due": due, "hold_gross": None, "hold_net": None, "hold_stop_net": None, "delta": None,
               "sat_through": None}
        if due and (k == 0 or ip is not None) and ro.get("close_pct") is not None:
            cp = ro["close_pct"]
            if k == 0:
                g, x_raw = cp, fill * (1 + cp / 100)
                lows = []
            else:
                c0 = float(P["c"][ip])
                win = [i for i, d in enumerate(P["d"]) if p < d <= pk]
                ck = float(P["c"][win[-1]]) if win else c0
                exd = P["d"][win[-1]] if win else p
                g = ((1 + cp / 100) * ck / c0 - 1) * 100
                x_raw = ck * factor(sp, exd)
                lows = [(P["d"][i], float(P["o"][i]) * fp, float(P["l"][i]) * fp, factor(sp, P["d"][i]))
                        for i in win]
            hn = net_pct_split(fill, fill * (1 + g / 100), x_raw)
            hs = hn
            if stop is not None and stop_same:
                hs = ro["house_net"]
            elif stop is not None:
                for d, o_f, l_f, fd in lows:
                    if l_f <= stop:
                        X = min(stop, o_f)
                        hs = net_pct_split(fill, X, X * fd / fp if fp else X)
                        break
            sat = [x for x in ([min_1m] if min_1m is not None else []) + [x[2] for x in lows]]
            rec.update(hold_gross=g, hold_net=hn, hold_stop_net=hs, delta=hn - ro["house_net"],
                       sat_through=((min(sat) / fill - 1) * 100) if sat else None)
        out[k] = rec
    return out


# ── the like-for-like quick dump (PQ.rows_from_dump's input) ────────────────────────────────────────────────────
def quick_dump(out: str, rings: list, grades: dict, floats: dict, *, through: Optional[str] = None) -> tuple:
    """(dump.pkl, floats.pkl) under out/quick/ — the 12-10 dump recipe: one row per ring (result = the stored same
    outcome), frames = the ring day's 1-minute bars (premarket + RTH + after hours), today's float."""
    rows, frames = [], {}
    for r in rings:
        if through is not None and r["date"] > through:
            continue
        same = (grades.get(r["id"]) or {}).get("same") or {}
        rows.append({"symbol": r["symbol"], "date": r["date"], "kind": r["kind"], "setup": r.get("setup"),
                     "at_utc": r["at_utc"], "trigger": r.get("trigger"), "stop": r.get("stop"),
                     "result": same.get("outcome"), "best_pct": same.get("best_pct")})
        key = f"{r['symbol']}|{r['date']}"
        if key in frames:
            continue
        b = CO.load_bars(out, r["symbol"], r["date"])
        if b is None or not len(b["t_ns"]):
            continue
        f = CO.frame_of(b)[["open", "high", "low", "close", "volume"]]
        frames[key] = f
    os.makedirs(CO.path(out, "quick"), exist_ok=True)
    dp, fp = CO.path(out, "quick", "dump.pkl"), CO.path(out, "quick", "floats.pkl")
    with open(dp, "wb") as fh:
        pickle.dump({"rows": rows, "frames": frames}, fh)
    with open(fp, "wb") as fh:
        pickle.dump({s: {"float_shares": v} for s, v in (floats or {}).items()}, fh)
    return dp, fp


# ── the stage ────────────────────────────────────────────────────────────────────────────────────────────────────
def _splits_all(out: str, syms) -> dict:
    return {s: (CO._split_rec(out, s) or {}) for s in syms}


def _bars_tuples(out: str, sym: str, isos) -> list:
    return L._merge(*[CO.tuples_of(CO.load_bars(out, sym, i)) for i in sorted(set(isos))])


def _first_rth_open(bars: Optional[dict]) -> Optional[float]:
    if not bars:
        return None
    for s, o in zip(bars["session"], bars["o"]):
        if s == "rth" and np.isfinite(o) and o > 0:
            return float(o)
    return None


def compute(out: str) -> list:
    """Every outcome row (list-days and rings) — shared by `outcomes` and `outcomes --check`."""
    feats = CO.jsonl_read(CO.path(out, "features.jsonl"))
    lists = CO.jload(CO.path(out, "lists.json"))
    rings = {r["id"]: r for r in CO.jload(CO.path(out, "rings.json"))}
    grades = CO.read_grades(out)
    cal = lists["cal"]
    cidx = CO.cal_index(cal)
    panel = load_panel(out)
    splits = _splits_all(out, {u["symbol"] for u in feats})
    last_daily = CO.last_daily_of(out)
    rows = []
    for u in feats:
        if u["type"] == "ld":
            fw = forward(panel, splits, u["symbol"], u["anchor"], K.HORIZONS, last_daily, cal=cal, cidx=cidx,
                         open_px=_first_rth_open(CO.load_bars(out, u["symbol"], u["date"])))
            rec = {"uid": u["uid"], "date": u["date"], "type": "ld", "no_daily_anchor": fw["no_daily_anchor"]}
            for k in K.HORIZONS:
                for f, v in fw[k].items():
                    rec[f"{f}_{k}"] = v
            rows.append(rec)
        else:
            r = rings[u["id"]]
            bars = _bars_tuples(out, r["symbol"], [r["date"], u["play_day"]])
            g = (grades.get(r["id"]) or {}).get(K.SAME)
            ro = ring_outcome(r, g, bars)
            rec = {"uid": u["uid"], "date": u["date"], "type": "ring"}
            rec.update({k: v for k, v in ro.items()})
            ha = hold_arms(r, ro, bars, panel, splits, K.HORIZONS, last_daily, cal=cal, cidx=cidx)
            for k, h in ha.items():
                for f, v in h.items():
                    rec[f"{f}_{k}"] = v
            rows.append(rec)
    return rows


def check_counts(rows: list, feats: list) -> dict:
    """Integers only: per field the count of values and of None, and the count of each K.DROPS reason."""
    fields: dict = {}
    for r in rows:
        for k, v in r.items():
            if k in ("uid", "date", "type"):
                continue
            f = fields.setdefault(f"{r['type']}.{k}", {"values": 0, "none": 0})
            f["none" if v is None else "values"] += 1
    drops = {d: 0 for d in K.DROPS}
    for u in feats:
        if u["type"] == "ld":
            for d in ("burn_in", "seen_after_close"):
                drops[d] += int(bool(u.get(d)))
            drops["unknown_prior"] += int(bool(u.get("unknown_prior")))
        reason = u.get("reason")
        if reason in drops:
            drops[reason] += 1
    for r in rows:
        if r["type"] == "ld":
            drops["no_daily_anchor"] += int(bool(r.get("no_daily_anchor")))
            drops["not_due"] += int(r.get(f"due_{K.PRIMARY_K}") is False)
        else:
            drops["split_grade"] += int(bool(r.get("split_grade")))
    return {"fields": dict(sorted(fields.items())), "drops": drops, "rows": len(rows)}


def outcomes(out: str, prereg_commit: Optional[str], *, check: bool = False, freeze_ok=None) -> dict:
    """check → outcomes_check.json (integers only; no outcomes.jsonl). Else: refuses (FreezeError) without freeze 1, a
    matching freeze, or `prereg_commit`; writes outcomes.jsonl (each line opens with uid then date) + the quick dump."""
    if not check:
        if not prereg_commit or not os.path.exists(CO.path(out, "freeze1.json")):
            raise CO.FreezeError("outcomes needs freeze 1 and --prereg-commit")
        if freeze_ok is not None and not freeze_ok():
            raise CO.FreezeError("freeze 1 no longer matches")
    feats = CO.jsonl_read(CO.path(out, "features.jsonl"))
    rows = compute(out)
    if check:
        body = check_counts(rows, feats)
        CO.jdump(CO.path(out, "outcomes_check.json"), body)
        return body
    CO.jsonl_write(CO.path(out, "outcomes.jsonl"), rows)
    lists = CO.jload(CO.path(out, "lists.json"))
    parity = CO.jload(CO.path(out, "parity.json")) if os.path.exists(CO.path(out, "parity.json")) else {}
    quick_dump(out, CO.jload(CO.path(out, "rings.json")), CO.read_grades(out), parity.get("floats_today") or {},
               through=(lists.get("window") or {}).get("last_graded_same"))
    CO.jdump(CO.path(out, "outcomes_meta.json"), {"prereg_commit": prereg_commit, "rows": len(rows)})
    return {"rows": len(rows), "prereg_commit": prereg_commit}


def frame_index(rows_: list) -> pd.DataFrame:                    # pragma: no cover — a reading aid for the main session
    return pd.DataFrame(rows_)
