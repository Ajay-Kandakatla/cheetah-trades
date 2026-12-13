"""🇸🇪 Qullamaggie study (2026-12-13) — controls, intervals and the word. PURE: no file, no clock, no network.

The CIs are the house ones (`scripts.gajjala_study.cluster_ci` / `cluster_delta_ci`, now with a `ci_pct` keyword);
the bars are the house ones (`explosive_study.MIN_BUCKET_N`, `gajjala_study.MIN_CLUSTERS`,
`strategy_lab_2026_10_29.PLACEBO_SETS` / `PLACEBO_BEAT_SHARE`). The words (spec §3.10, prereg §7):

    TOO_SMALL  n < EX.MIN_BUCKET_N  or  weeks < S.MIN_CLUSTERS  (events or matched)
    EDGE       all: Δ week-CI (family) > 0 on R_net AND on % net · Δ symbol-CI > 0 · set placebo passed
               · H1 > 0 and H2 > 0 with H2 CI > 0 (H2 >= S.MIN_CLUSTERS weeks) · no LOO sign flip
               · minus-top-5 Δ > 0 · P-A Δ > 0 · pays (events' R_net week-CI > 0)
    LEAD       Δ week-CI (family) > 0 on R_net AND on % net, events' mean R_net > 0, any other EDGE clause fails
    INVERTED   Δ week-CI < 0 · Δ symbol-CI < 0 · set placebo failed_low · H1 < 0 and H2 < 0 · no LOO flip
    NULL       otherwise
    flags      before_costs_only · beats_placebo_but_loses · r_only
"""
from __future__ import annotations

import math
from datetime import date
from typing import Optional

import numpy as np

from scripts import explosive_study as EX
from scripts import gajjala_study as S
from scripts import strategy_lab_2026_10_29 as LAB

WORDS = ("TOO_SMALL", "EDGE", "LEAD", "INVERTED", "NULL")
FLAGS = ("before_costs_only", "beats_placebo_but_loses", "r_only")
MINUS_TOP = (5, 10)                 # spec §3.10 "minus top 5 / 10 trades" — INFERRED, HIS CALL #33


def family_ci_pct(m: int) -> tuple:
    """The family interval for m families: (2.5 / m, 100 - 2.5 / m) — m = 2 -> (1.25, 98.75)."""
    lo = S.CI_PCT[0] / m
    return (lo, 100 - lo)


def week_key(day_iso) -> str:
    y, w, _ = date.fromisoformat(str(day_iso)[:10]).isocalendar()
    return f"{y}-W{w:02d}"


def _mean(xs) -> Optional[float]:
    v = [float(x) for x in xs if x is not None and math.isfinite(float(x))]
    return float(np.mean(v)) if v else None


def _pos(ci) -> bool:
    return ci is not None and ci[0] > 0


def _neg(ci) -> bool:
    return ci is not None and ci[1] < 0


# ── per-event deltas, leave-one-out, minus-top ──────────────────────────────────────────────────────────────────
def per_event_delta(events: list, matched: dict, field: str = "r") -> list:
    """events = [{"id","r","pct","week","symbol",...}], matched = {event id: [placebo rows]} -> the events that have
    matched rows, each with "delta" = value - mean(matched values)."""
    out = []
    for ev in events:
        rows = [m[field] for m in matched.get(ev["id"], []) if m.get(field) is not None]
        if ev.get(field) is None or not rows:
            continue
        out.append(dict(ev, delta=float(ev[field]) - float(np.mean(rows))))
    return out


def loo_flip(deltas: list) -> dict:
    """Leave out the top symbol and the top week (largest summed per-event Δ): does the mean Δ change sign?"""
    full = _mean(d["delta"] for d in deltas)
    out = {"full": full, "minus_symbol": None, "minus_week": None, "flip": False}
    if full is None:
        return out
    for key, name in (("symbol", "minus_symbol"), ("week", "minus_week")):
        sums: dict = {}
        for d in deltas:
            sums[d[key]] = sums.get(d[key], 0.0) + d["delta"]
        if not sums:
            continue
        top = max(sorted(sums), key=lambda k: sums[k] if full > 0 else -sums[k])
        rest = _mean(d["delta"] for d in deltas if d[key] != top)
        out[name] = rest
        if rest is not None and (rest > 0) != (full > 0):
            out["flip"] = True
    return out


def minus_top(deltas: list, k: int, *, draws=S.BOOT_DRAWS) -> dict:
    """Drop the k largest per-event Δ; mean and week-CI of the rest."""
    keep = sorted(deltas, key=lambda d: (-d["delta"], d["id"]))[k:]
    return {"k": k, "mean": _mean(d["delta"] for d in keep),
            "ci": S.cluster_ci([d["delta"] for d in keep], [d["week"] for d in keep], draws=draws) if keep else None}


def set_placebo(events: list, matched: dict, *, sets=None, seed=S.BOOT_SEED, field: str = "r") -> dict:
    """LAB.PLACEBO_SETS resamples of ONE matched row per event from its drawn pool: the share of sets whose mean is
    under the events' mean (passed when >= LAB.PLACEBO_BEAT_SHARE) and over it (failed_low likewise)."""
    sets = LAB.PLACEBO_SETS if sets is None else int(sets)
    evs = [e for e in events if e.get(field) is not None and matched.get(e["id"])]
    if not evs:
        return {"sets": 0, "beat_share": None, "low_share": None, "result": "n/a"}
    ev_mean = float(np.mean([e[field] for e in evs]))
    rng = np.random.default_rng(seed)
    pools = [[m[field] for m in matched[e["id"]] if m.get(field) is not None] for e in evs]
    pools = [p for p in pools if p]
    means = np.empty(sets)
    for s in range(sets):
        means[s] = np.mean([p[int(rng.integers(0, len(p)))] for p in pools])
    beat, low = float((means < ev_mean).mean()), float((means > ev_mean).mean())
    result = "passed" if beat >= LAB.PLACEBO_BEAT_SHARE else ("failed_low" if low >= LAB.PLACEBO_BEAT_SHARE
                                                              else "neither")
    return {"sets": sets, "beat_share": beat, "low_share": low, "result": result}


def longest_losing_streak(values_in_date_order) -> int:
    best = cur = 0
    for v in values_in_date_order:
        if v is not None and v < 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


# ── the word ────────────────────────────────────────────────────────────────────────────────────────────────────
def word_of(c: dict) -> dict:
    """c = the clause inputs:
      n, weeks, n_matched, weeks_matched,
      d_week_ci_r, d_week_ci_pct (family), d_symbol_ci, set_placebo ("passed"|"failed_low"|"neither"|"n/a"),
      h1, h2 (mean Δ per half), h2_ci, h2_weeks, loo_flip (bool), minus_top5 (mean Δ), pa_delta (mean Δ),
      events_r_ci (events' R_net week-CI), events_mean_r, events_r_ci_zero (before costs), d_week_ci_r_any (bool,
      the 95% Δ R CI) -> {"word", "flags", "failed": [clause]}."""
    flags = []
    dr, dp = c.get("d_week_ci_r"), c.get("d_week_ci_pct")
    if _pos(dr) and not _pos(dp):
        flags.append("r_only")
    if _pos(c.get("events_r_ci_zero")) and not _pos(c.get("events_r_ci")):
        flags.append("before_costs_only")
    if _pos(dr) and not (c.get("events_mean_r") is not None and c["events_mean_r"] > 0):
        flags.append("beats_placebo_but_loses")
    small = (c.get("n", 0) < EX.MIN_BUCKET_N or (c.get("weeks") or 0) < S.MIN_CLUSTERS
             or c.get("n_matched", 0) < EX.MIN_BUCKET_N or (c.get("weeks_matched") or 0) < S.MIN_CLUSTERS)
    if small:
        return {"word": "TOO_SMALL", "flags": flags, "failed": ["size"]}
    clauses = {
        "delta_week_r": _pos(dr),
        "delta_week_pct": _pos(dp),
        "delta_symbol": _pos(c.get("d_symbol_ci")),
        "set_placebo": c.get("set_placebo") == "passed",
        "halves": bool(c.get("h1") is not None and c["h1"] > 0 and c.get("h2") is not None and c["h2"] > 0
                       and _pos(c.get("h2_ci")) and (c.get("h2_weeks") or 0) >= S.MIN_CLUSTERS),
        "no_loo_flip": not c.get("loo_flip", True),
        "minus_top5": c.get("minus_top5") is not None and c["minus_top5"] > 0,
        "pa": c.get("pa_delta") is not None and c["pa_delta"] > 0,
        "pays": _pos(c.get("events_r_ci")),
    }
    failed = [k for k, ok in clauses.items() if not ok]
    if not failed:
        return {"word": "EDGE", "flags": flags, "failed": []}
    if clauses["delta_week_r"] and clauses["delta_week_pct"] and c.get("events_mean_r") is not None \
            and c["events_mean_r"] > 0:
        return {"word": "LEAD", "flags": flags, "failed": failed}
    inverted = (_neg(dr) and _neg(c.get("d_symbol_ci")) and c.get("set_placebo") == "failed_low"
                and c.get("h1") is not None and c["h1"] < 0 and c.get("h2") is not None and c["h2"] < 0
                and not c.get("loo_flip", True))
    if inverted:
        return {"word": "INVERTED", "flags": flags, "failed": failed}
    return {"word": "NULL", "flags": flags, "failed": failed}


# ── one family's numbers ────────────────────────────────────────────────────────────────────────────────────────
def family_numbers(events: list, matched: dict, pa: dict, *, oos_from: str, family_m: int,
                   n_candidates: int, skips: dict, draws=S.BOOT_DRAWS) -> dict:
    """events = settled event rows {"id","day","symbol","week","r","pct","r_zero","pct_zero","risk_pct","stop_out",
    "hold","thin","gone"}; matched = {id: [P-C rows with "r","pct","week","symbol"]}; pa = {id: [P-A rows]}.
    -> (the measured-json family block, the extra numbers for results.json)."""
    fam = family_ci_pct(family_m)
    evs = sorted([e for e in events if e.get("r") is not None], key=lambda e: (e["day"], e["id"]))
    deltas = per_event_delta(evs, matched, "r")
    pl_rows = [(e, m) for e in evs for m in matched.get(e["id"], []) if m.get("r") is not None]
    ev_r, ev_w, ev_s = [e["r"] for e in evs], [e["week"] for e in evs], [e["symbol"] for e in evs]
    # placebo values are keyed by their EVENT's week / symbol so a draw resamples with its event (spec §3.10)
    pl_r = [m["r"] for _, m in pl_rows]
    pl_w, pl_s = [e["week"] for e, _ in pl_rows], [e["symbol"] for e, _ in pl_rows]
    pl_rows_pct = [(e, m) for e in evs for m in matched.get(e["id"], []) if m.get("pct") is not None]
    d_week_r = S.cluster_delta_ci(ev_r, ev_w, pl_r, pl_w, draws=draws, ci_pct=fam) if evs and pl_r else None
    d_week_pct = S.cluster_delta_ci([e["pct"] for e in evs], ev_w, [m["pct"] for _, m in pl_rows_pct],
                                    [e["week"] for e, _ in pl_rows_pct], draws=draws, ci_pct=fam) \
        if evs and pl_rows_pct else None
    d_sym = S.cluster_delta_ci(ev_r, ev_s, pl_r, pl_s, draws=draws, ci_pct=fam) if evs and pl_r else None
    sp = set_placebo(evs, matched)
    h = []
    halves = {}
    for name, sel in (("H1", lambda e: e["day"] < oos_from), ("H2", lambda e: e["day"] >= oos_from)):
        he = [e for e in evs if sel(e)]
        hd = [d for d in deltas if sel(d)]
        hp = [(e, m) for e, m in pl_rows if sel(e)]
        ci = S.cluster_delta_ci([e["r"] for e in he], [e["week"] for e in he], [m["r"] for _, m in hp],
                                [e["week"] for e, _ in hp], draws=draws) if he and hp else None
        mean = _mean(d["delta"] for d in hd)
        halves[name] = {"mean": mean, "ci": ci, "weeks": len({e["week"] for e in he})}
        h.append({"half": name, "n": len(he), "mean": mean, "ci": ci})
    loo = loo_flip(deltas)
    mt = [minus_top(deltas, k, draws=draws) for k in MINUS_TOP]
    pa_d = per_event_delta(evs, pa, "r")
    terc = []
    risks = [e["risk_pct"] for e in deltas if e.get("risk_pct") is not None]
    if risks:
        cuts = np.percentile(risks, [100 / 3, 200 / 3])
        for ti in range(3):
            sel = [d for d in deltas if d.get("risk_pct") is not None
                   and int(np.searchsorted(cuts, d["risk_pct"], side="right")) == ti]
            terc.append({"tercile": ti + 1, "n": len(sel), "delta": _mean(d["delta"] for d in sel)})
    ev_r_ci = S.cluster_ci(ev_r, ev_w, draws=draws) if evs else None
    ev_r0_ci = S.cluster_ci([e["r_zero"] for e in evs], ev_w, draws=draws) if evs else None
    ev_pct_ci = S.cluster_ci([e["pct"] for e in evs], ev_w, draws=draws) if evs else None
    mean_r = _mean(ev_r)
    clause = {"n": len(evs), "weeks": len(set(ev_w)), "n_matched": len(pl_r), "weeks_matched": len(set(pl_w)),
              "d_week_ci_r": d_week_r, "d_week_ci_pct": d_week_pct, "d_symbol_ci": d_sym,
              "set_placebo": sp["result"], "h1": halves["H1"]["mean"], "h2": halves["H2"]["mean"],
              "h2_ci": halves["H2"]["ci"], "h2_weeks": halves["H2"]["weeks"], "loo_flip": loo["flip"],
              "minus_top5": mt[0]["mean"], "pa_delta": _mean(d["delta"] for d in pa_d),
              "events_r_ci": ev_r_ci, "events_mean_r": mean_r, "events_r_ci_zero": ev_r0_ci}
    w = word_of(clause)
    pcts = [e["pct"] for e in evs]
    block = {
        "word": w["word"], "n_candidates": int(n_candidates), "n": len(evs), "weeks": len(set(ev_w)),
        "symbols": len(set(ev_s)),
        "r_net": {"mean": mean_r, "ci": ev_r_ci},
        "pct_net": {"mean": _mean(pcts), "ci": ev_pct_ci},
        "delta": {"mean": _mean(d["delta"] for d in deltas), "ci_week": d_week_r, "ci_symbol": d_sym},
        "delta_pct": {"mean": _mean(d["delta"] for d in per_event_delta(evs, matched, "pct")),
                      "ci_week": d_week_pct},
        "win_pct": (100.0 * sum(1 for x in pcts if x > 0) / len(pcts)) if pcts else None,
        "stop_pct": (100.0 * sum(1 for e in evs if e.get("stop_out")) / len(evs)) if evs else None,
        "median_pct": float(np.median(pcts)) if pcts else None,
        "hold_median": float(np.median([e["hold"] for e in evs])) if evs else None,
        "longest_losing_streak": longest_losing_streak(ev_r),
        "skips": {str(k): int(v) for k, v in sorted((skips or {}).items())},
        "halves": h, "minus_top": mt, "risk_terciles": terc, "flags": w["flags"],
    }
    extra = {"failed": w["failed"], "set_placebo": sp, "loo": loo,
             "usd_per_100_risked": None if mean_r is None else 100.0 * mean_r,
             "before_costs_r": _mean(e["r_zero"] for e in evs),
             "thin_share": (sum(1 for e in evs if e.get("thin")) / len(evs)) if evs else None,
             "gone_share": (sum(1 for e in evs if e.get("gone")) / len(evs)) if evs else None,
             "pa_n": len(pa_d), "clauses": clause}
    return block, extra
