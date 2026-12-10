"""🅿️ Premarket volume vs float — the quick read behind the 🅿️ tag's ⓘ lines (spec tapetags §3.3, 2026-12-10).

Re-runnable port of the three quick scripts in eod-audits/research/2026-12-10_vol100m_float1m_quick/ (winpm2.py,
dip.py, pm.py), logic ported line for line:
  · win rows   (winpm2.py) — one row per name-day (the alert with the best run kept): premarket volume counted ONLY
                 BEFORE the alert (04:00 ≤ ET < 09:30 and before the alert minute) ÷ TODAY's float; winner = the best
                 high after the alert ≥ +WIN_PCT% from the trigger.
  · dip rows   (dip.py)    — one row per name-day (best peak kept): after the trigger is hit, the lowest low before the
                 peak; `stopped_first` = that low ≤ GG's stop.
  · trade rows (pm.py)     — one row per GRADED alert (result win / loss), GG's +1R / −1R. Premarket counted BEFORE the
                 alert (the winpm2 basis, the same as the win rows) — pm.py summed the WHOLE premarket; the main session
                 (12-10) fixed the trade line to the before-alert basis so both lines measure the same thing.

Re-run (host venv, isolated):
  backend/.venv/bin/python -I backend/scripts/pm_rotation_quick_2026_12_10.py --rebuild --dump <dump.pkl> --floats <floats.pkl>
      → writes the three frozen row CSVs beside this file, then measures and writes the JSON.
  backend/.venv/bin/python -I backend/scripts/pm_rotation_quick_2026_12_10.py
      → reads the frozen CSVs and writes backend/scripts/pm_rotation_quick_measured.json.

The JSON is written ONLY when the acceptance gate (the README's numbers, ACCEPT below) reproduces; a mismatch exits 2
and writes nothing. stdlib + numpy only; `--rebuild` imports pandas because the dump pickles pandas frames.
Display only — never a filter, sort, gate, push, alert, lane or Auto-Pilot input.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from datetime import datetime, time as dtime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROWS_CSV = HERE / "pm_rotation_quick_rows_2026_12_10.csv"
DIPS_CSV = HERE / "pm_rotation_quick_dips_2026_12_10.csv"
TRADES_CSV = HERE / "pm_rotation_quick_trades_2026_12_10.csv"
OUT_JSON = HERE / "pm_rotation_quick_measured.json"
STUDY = "pm_rotation_quick_2026_12_10"
SCRIPT = "backend/scripts/pm_rotation_quick_2026_12_10.py"

CUT_PCT = 25.0              # the quick study's ONE cut (winpm2.py / dip.py `pmf >= .25`)
WIN_PCT = 15.0              # winner = ≥ +15% from the trigger (== WC.RUNNERS_SEAT_APLUS_PCT; a test pins it)
PM_OPEN = dtime(4, 0)       # winpm2.py's premarket window (== DD.ET_PREMARKET_OPEN / DD.ET_RTH_OPEN; a test pins it)
PM_CLOSE = dtime(9, 30)
SEED = 8                    # winpm2.py's bootstrap seed (reproduces its name-clustered CI); placebo / dip / by_cut seeds
                            # are SEED + a fixed offset each (_SEEDS)
N_BOOT = 2000               # winpm2.py / pm.py's bootstrap count
N_PERM = 2000               # MINE — name-level label-shuffle placebo draws (two-sided, (k + 1) / (N + 1))
_SEEDS = {"win15_boot": 0, "win15_perm": 1, "dip_boot": 2, "dip_perm": 3, "cut_lo_boot": 4, "cut_lo_perm": 5,
          "cut_hi_boot": 6, "cut_hi_perm": 7}

# The acceptance gate (spec §3.3): the README / main-session numbers. A mismatch → STOP; never hand-edit a number.
ACCEPT = {
    ("win15", "hi_rate"): 31.1, ("win15", "lo_rate"): 19.4, ("win15", "diff"): 11.7,
    ("win15", "n_hi"): 366, ("win15", "n_lo"): 644,
    ("dip", "all", "stop_first_pct"): 44.7, ("dip", "all", "median_dip_pct"): -4.1, ("dip", "all", "n"): 237,
    ("dip", "hi", "stop_first_pct"): 48.2, ("dip", "hi", "median_dip_pct"): -5.9, ("dip", "hi", "n"): 110,
    ("dip", "lo", "stop_first_pct"): 41.4, ("dip", "lo", "median_dip_pct"): -2.7, ("dip", "lo", "n"): 116,
    ("trade", "won_pct"): 46.2, ("trade", "mean_r"): -0.08, ("trade", "n"): 301,
}

WIN_FIELDS = ("sym", "date", "best", "pmv", "flt", "pmf")
DIP_FIELDS = ("sym", "date", "peak", "dip", "dipR", "stopped_first", "risk", "pmf")
TRADE_FIELDS = ("sym", "date", "kind", "win", "pmb", "flt", "pmf")
_BOOL = {"stopped_first", "win"}
_STR = {"sym", "date", "kind"}


# ── rows (the three quick scripts, ported) ───────────────────────────────────────────────────────────────────────────
def rows_from_dump(dump_pkl, floats_pkl):
    """(win_rows, dip_rows, trade_rows) from the frozen dump — winpm2.py, dip.py and pm.py's row logic, line for line
    (pm.py's premarket = BEFORE the alert, the winpm2 basis). Lists of plain dicts (None for a missing number)."""
    import pickle

    import pandas as pd

    with open(dump_pkl, "rb") as fh:
        d = pickle.load(fh)
    with open(floats_pkl, "rb") as fh:
        fl = pickle.load(fh)

    def _flt(sym):
        return (fl.get(sym) or {}).get("float_shares")

    def _frame(r):
        f = d["frames"].get(f"{r['symbol']}|{r['date']}")
        if f is None:
            return None, None, None
        et = f.index.tz_localize("UTC").tz_convert("America/New_York")
        at = pd.Timestamp(r["at_utc"]).tz_convert("America/New_York")
        return f, et, at

    def _pm_before(f, et, at):
        return f[(et.time >= PM_OPEN) & (et.time < PM_CLOSE) & (et < at)]

    # winpm2.py
    out = {}
    for r in d["rows"]:
        if not r["at_utc"] or not r.get("trigger"):
            continue
        f, et, at = _frame(r)
        if f is None:
            continue
        after = f[(et >= at)]
        trig = float(r["trigger"])
        best = (after["high"].max() / trig - 1) * 100 if len(after) and after["high"].max() >= trig else None
        pmv = float(_pm_before(f, et, at)["volume"].sum())
        flt = _flt(r["symbol"])
        k = (r["symbol"], r["date"])
        o = out.get(k)
        if o is None or (best or -1) > (o["best"] or -1):
            out[k] = dict(sym=r["symbol"], date=r["date"], best=None if best is None else float(best), pmv=pmv,
                          flt=None if flt is None else float(flt), pmf=pmv / flt if flt else None)
    win_rows = list(out.values())

    # dip.py
    best_dip = {}
    for r in d["rows"]:
        if not r["at_utc"] or not r.get("trigger") or not r.get("stop"):
            continue
        f, et, at = _frame(r)
        if f is None:
            continue
        a = f[et >= at]
        trig, stop = float(r["trigger"]), float(r["stop"])
        if not len(a) or not (trig > stop > 0):
            continue
        hit = np.where(a["high"].values >= trig)[0]
        if not len(hit):
            continue
        b = a.iloc[hit[0]:]
        pk = int(np.argmax(b["high"].values))
        peak = b["high"].values[pk] / trig - 1
        low = b.iloc[:pk + 1]["low"].min()
        pm = _pm_before(f, et, at)
        flt = _flt(r["symbol"])
        rec = dict(sym=r["symbol"], date=r["date"], peak=float(100 * peak), dip=float(100 * (low / trig - 1)),
                   dipR=float((low - trig) / (trig - stop)), stopped_first=bool(low <= stop),
                   risk=float(100 * (1 - stop / trig)), pmf=float(pm["volume"].sum() / flt) if flt else None)
        k = (r["symbol"], r["date"])
        if k not in best_dip or rec["peak"] > best_dip[k]["peak"]:
            best_dip[k] = rec
    dip_rows = list(best_dip.values())

    # pm.py (premarket BEFORE the alert — the winpm2 basis)
    trade_rows = []
    for r in d["rows"]:
        if r["result"] not in ("win", "loss") or not r["at_utc"]:
            continue
        f, et, at = _frame(r)
        if f is None:
            continue
        pmb = float(_pm_before(f, et, at)["volume"].sum())
        flt = _flt(r["symbol"])
        trade_rows.append(dict(sym=r["symbol"], date=r["date"], kind=r.get("kind"), win=r["result"] == "win",
                               pmb=pmb, flt=None if flt is None else float(flt), pmf=pmb / flt if flt else None))
    return win_rows, dip_rows, trade_rows


# ── frozen CSVs ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    return repr(float(v)) if isinstance(v, (float, np.floating)) else str(v)


def write_rows(path, rows, fields) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(fields)
        for r in rows:
            w.writerow([_cell(r.get(k)) for k in fields])


def read_rows_csv(path) -> list:
    out = []
    with open(path, newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            row = {}
            for k, v in rec.items():
                if k in _STR:
                    row[k] = v or None
                elif k in _BOOL:
                    row[k] = v == "1"
                else:
                    row[k] = float(v) if v != "" else None
            out.append(row)
    return out


def read_rows(rows_csv=ROWS_CSV, dips_csv=DIPS_CSV, trades_csv=TRADES_CSV):
    return read_rows_csv(rows_csv), read_rows_csv(dips_csv), read_rows_csv(trades_csv)


# ── measurement ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _r1(x):
    return None if x is None or not math.isfinite(x) else round(float(x), 1)


def _boot_diff(syms, ok, hi, seed, n_boot):
    """Name-clustered bootstrap of mean(ok | hi) − mean(ok | lo), in points — winpm2.py's ci(): names sorted (pandas
    groupby order), `rng.choice(S, S)` per draw, percentiles 2.5 / 97.5."""
    names = sorted(set(syms))
    ix = {s: i for i, s in enumerate(names)}
    hw, hn, lw, ln = (np.zeros(len(names)) for _ in range(4))
    for s, o, h in zip(syms, ok, hi):
        i = ix[s]
        if h:
            hn[i] += 1
            hw[i] += o
        else:
            ln[i] += 1
            lw[i] += o
    rng = np.random.default_rng(seed)
    b = np.empty(n_boot)
    with np.errstate(divide="ignore", invalid="ignore"):
        for j in range(n_boot):
            p = rng.choice(len(names), len(names))
            b[j] = hw[p].sum() / hn[p].sum() - lw[p].sum() / ln[p].sum()
    lo, hi_ = np.percentile(b, [2.5, 97.5])
    return _r1(100 * lo), _r1(100 * hi_)


def _placebo_p(syms, ok, hi, seed, n_perm):
    """Name-level placebo (review 2026-12-10: a row shuffle ignored that one name gives many rows, so its p was far too
    small). Each draw hands every name the hi / lo label vector of another name with the SAME number of rows (names
    permuted within equal-row-count strata), so the clustering the bootstrap CI respects is kept. Two-sided
    p = (k + 1) / (N + 1), k = draws with |diff| ≥ the observed |diff|."""
    ok = np.asarray(ok, dtype=float)
    hi = np.asarray(hi, dtype=bool)
    obs = abs(ok[hi].mean() - ok[~hi].mean())
    rows_of: dict = {}
    for i, s in enumerate(syms):
        rows_of.setdefault(s, []).append(i)
    strata: dict = {}
    for s in sorted(rows_of):
        strata.setdefault(len(rows_of[s]), []).append(s)
    rng = np.random.default_rng(seed)
    k = 0
    for _ in range(n_perm):
        h = np.empty_like(hi)
        for size in sorted(strata):
            names = strata[size]
            donors = rng.permutation(len(names))
            for s, d in zip(names, donors):
                h[rows_of[s]] = hi[rows_of[names[d]]]
        if h.all() or not h.any():
            continue
        if abs(ok[h].mean() - ok[~h].mean()) >= obs - 1e-12:
            k += 1
    return round((k + 1) / (n_perm + 1), 4)


def _split(rows, cut_pct, win_pct):
    x = [r for r in rows if r.get("pmf") is not None]
    syms = [r["sym"] for r in x]
    ok = [1.0 if (r.get("best") is not None and r["best"] >= win_pct) else 0.0 for r in x]
    hi = [r["pmf"] >= cut_pct / 100 for r in x]
    return syms, ok, hi


def _rate_block(syms, ok, hi, seed, n_boot, n_perm, boot_key, perm_key, *, names=False):
    ok_a, hi_a = np.asarray(ok, dtype=float), np.asarray(hi, dtype=bool)
    hr, lr = ok_a[hi_a].mean(), ok_a[~hi_a].mean()
    ci_lo, ci_hi = _boot_diff(syms, ok, hi, seed + _SEEDS[boot_key], n_boot)
    out = {"hi_rate": _r1(100 * hr), "lo_rate": _r1(100 * lr), "diff": _r1(100 * (hr - lr)), "ci_lo": ci_lo,
           "ci_hi": ci_hi, "n_hi": int(hi_a.sum()), "n_lo": int((~hi_a).sum())}
    if names:
        out["names_hi"] = len({s for s, h in zip(syms, hi) if h})
        out["names_lo"] = len({s for s, h in zip(syms, hi) if not h})
    out["placebo_p"] = _placebo_p(syms, ok, hi, seed + _SEEDS[perm_key], n_perm)
    return out


def _dip_stats(rows):
    if not rows:
        return {"stop_first_pct": None, "median_dip_pct": None, "n": 0, "names": 0}
    return {"stop_first_pct": _r1(100 * np.mean([1.0 if r["stopped_first"] else 0.0 for r in rows])),
            "median_dip_pct": _r1(float(np.median([r["dip"] for r in rows]))),
            "n": len(rows), "names": len({r["sym"] for r in rows})}


def cut_key(c) -> str:
    return f"{c:g}"


def measure(win_rows, dip_rows, trade_rows, seed=SEED, n_boot=N_BOOT, n_perm=N_PERM, cut_pct=CUT_PCT,
            win_pct=WIN_PCT) -> dict:
    """Every measured field of the JSON (no build stamp). Deterministic for a given seed."""
    syms, ok, hi = _split(win_rows, cut_pct, win_pct)
    win15 = _rate_block(syms, ok, hi, seed, n_boot, n_perm, "win15_boot", "win15_perm", names=True)

    by_cut = {}
    for c, bk, pk in ((cut_pct / 2, "cut_lo_boot", "cut_lo_perm"), (cut_pct * 2, "cut_hi_boot", "cut_hi_perm")):
        s2, o2, h2 = _split(win_rows, c, win_pct)
        by_cut[cut_key(c)] = _rate_block(s2, o2, h2, seed, n_boot, n_perm, bk, pk)

    t = [r for r in trade_rows if r.get("pmf") is not None and r["pmf"] >= cut_pct / 100]
    rs = [1.0 if r["win"] else -1.0 for r in t]
    trade = {"won_pct": _r1(100 * np.mean([1.0 if r["win"] else 0.0 for r in t])) if t else None,
             "mean_r": round(float(np.mean(rs)), 2) if t else None, "n": len(t)}

    w = [r for r in dip_rows if r["peak"] >= win_pct]
    wk = [r for r in w if r.get("pmf") is not None]
    w_hi = [r for r in wk if r["pmf"] >= cut_pct / 100]
    w_lo = [r for r in wk if r["pmf"] < cut_pct / 100]
    d_syms = [r["sym"] for r in wk]
    d_ok = [1.0 if r["stopped_first"] else 0.0 for r in wk]
    d_hi = [r["pmf"] >= cut_pct / 100 for r in wk]
    sf_hi, sf_lo = np.mean([r["stopped_first"] for r in w_hi]), np.mean([r["stopped_first"] for r in w_lo])
    d_ci_lo, d_ci_hi = _boot_diff(d_syms, d_ok, d_hi, seed + _SEEDS["dip_boot"], n_boot)
    dip = {"all": _dip_stats(w), "hi": _dip_stats(w_hi), "lo": _dip_stats(w_lo), "diff": _r1(100 * (sf_hi - sf_lo)),
           "ci_lo": d_ci_lo, "ci_hi": d_ci_hi, "placebo_p": _placebo_p(d_syms, d_ok, d_hi, seed + _SEEDS["dip_perm"], n_perm)}

    pct = np.asarray([100 * r["pmf"] for r in win_rows if r.get("pmf") is not None], dtype=float)
    q = np.percentile(pct, [50, 75, 90, 99])
    dates = sorted(r["date"] for r in win_rows)
    return {
        "window": {"from": dates[0], "to": dates[-1]},
        "population": "alerts with a trigger (win15, by_cut, dip); graded alerts only (trade)",
        "pm_basis": "before_alert",
        "float_basis": "today",
        "cut_pct": cut_pct,
        "win_pct": win_pct,
        "win15": win15,
        "by_cut": by_cut,
        "trade": trade,
        "dip": dip,
        "pct_quantiles": {"p50": _r1(q[0]), "p75": _r1(q[1]), "p90": _r1(q[2]), "p99": _r1(q[3])},
        "share_ge_100": _r1(100 * float((pct >= 100).mean())),
        "seed": seed,
        "n_boot": n_boot,
        "n_perm": n_perm,
        "placebo": "name-level label shuffle (names permuted within equal-row-count strata), two-sided, (k + 1) / (N + 1)",
    }


def _get(m, path):
    for k in path:
        m = m[k]
    return m


def acceptance(m) -> list:
    """The mismatches against ACCEPT ([] = the gate passes)."""
    return [(".".join(p), v, _get(m, p)) for p, v in ACCEPT.items() if _get(m, p) != v]


def notes(m) -> list:
    t = m["trade"]
    return [
        "Trade line = premarket counted BEFORE the alert (the winpm2 basis, the same as the win15 line): "
        f"{t['won_pct']}% won, {t['mean_r']:+.2f}R, n {t['n']}.",
        "The quick README's 46.7% / -0.07R was hand-pooled across pm.py's two WHOLE-premarket buckets "
        "(25-100% and >= 100% of float) — a different basis; superseded by the line above (main session 2026-12-10).",
        "Inputs: the scratchpad macdq/dump.pkl + floats.pkl (spec §1.6), NOT the stale eod-audits winpm_rows.csv.",
        "by_cut = the two neighbour cuts (cut / 2, cut * 2) — robustness only: never on a chip, never a gate.",
    ]


def build(m, built_at=None) -> dict:
    body = {"study": STUDY, "script": SCRIPT,
            "built_at": built_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    body.update(m)
    body["notes"] = notes(m)
    return body


META_KEYS = ("study", "script", "built_at", "notes")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rebuild", action="store_true", help="re-cut the three row CSVs from the dump first")
    ap.add_argument("--dump")
    ap.add_argument("--floats")
    ap.add_argument("--out", default=str(OUT_JSON))
    a = ap.parse_args(argv)
    if a.rebuild:
        if not (a.dump and a.floats):
            ap.error("--rebuild needs --dump and --floats")
        wr, dr, tr = rows_from_dump(a.dump, a.floats)
        write_rows(ROWS_CSV, wr, WIN_FIELDS)
        write_rows(DIPS_CSV, dr, DIP_FIELDS)
        write_rows(TRADES_CSV, tr, TRADE_FIELDS)
        print(f"rows: win {len(wr)} · dip {len(dr)} · trade {len(tr)}")
    m = measure(*read_rows())
    bad = acceptance(m)
    print(json.dumps(m, indent=1, ensure_ascii=False))
    if bad:
        for p, want, got in bad:
            print(f"ACCEPTANCE MISMATCH {p}: want {want}, got {got}", file=sys.stderr)
        print("STOP — JSON not written.", file=sys.stderr)
        return 2
    Path(a.out).write_text(json.dumps(build(m), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
