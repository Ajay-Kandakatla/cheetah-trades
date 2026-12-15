"""Auditor re-checks of the apluspat backtest (2026-12-15). Read-only, stdlib only, reads data/features.csv.

Run: python3 -I backend/scripts/aplus_multiday_audit_checks.py <research dir>/data/features.csv
Seed 20261215, 10,000 date-cluster draws (same as the backtest).
"""
import csv
import math
import random
import sys
from collections import Counter, defaultdict

SEED = 20261215
DRAWS = 10_000
BPS = 0.001
SLIP = 0.01


def f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def clean(r):
    if r["split_unchecked"] in ("True", "1"):
        return False
    c1, b = f(r["close_d1"]), f(r["base_px"])
    if not c1 or not b or not (0.5 <= b / c1 <= 3.0):
        return False
    if r["cohort"] == "S":
        k = f(r["raw_over_cache"])
        if k is None or not (0.5 <= k <= 2.0):
            return False
    return True


def net(e, x, slip=SLIP, bps=BPS):
    ce, cx = bps + slip / e, bps + slip / x
    return (x * (1 - cx) - e * (1 + ce)) / e * 100.0


def exit_from_net(e, n):
    """Invert the house formula (slip $0.01, 10 bps) to the as-traded exit price."""
    ce = BPS + SLIP / e
    return (e * (1 + ce) + e * n / 100.0 + SLIP) / (1 - BPS)


def boot(vals, clus, draws=DRAWS, seed=SEED):
    keys = sorted(set(clus))
    if len(keys) < 2:
        return None
    S, C = defaultdict(float), defaultdict(int)
    for v, c in zip(vals, clus):
        S[c] += v
        C[c] += 1
    rng = random.Random(seed)
    out = []
    for _ in range(draws):
        s = n = 0
        for _ in keys:
            k = keys[rng.randrange(len(keys))]
            s += S[k]
            n += C[k]
        out.append(s / n)
    out.sort()
    return [round(out[int(0.025 * draws)], 2), round(out[int(0.975 * draws) - 1], 2)]


def med(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def line(tag, vals, clus):
    if not vals:
        print(f"  {tag}: n 0")
        return
    print(f"  {tag}: n {len(vals)} / {len(set(clus))} dates, mean {sum(vals)/len(vals):+.2f}, median {med(vals):+.2f},"
          f" date CI {boot(vals, clus)}")


def main(path):
    R = list(csv.DictReader(open(path, newline="")))
    G = [r for r in R if r["cohort"] == "G"]
    S = [r for r in R if r["cohort"] == "S"]

    print("A. Rule 7 G-NOCARRY sensitivity (OOS, scale-clean, paired net_c - net_b)")
    base = [r for r in G if r["sample"] == "OOS" and clean(r) and f(r["net_b"]) is not None and f(r["net_c"]) is not None]
    d = [(f(r["net_c"]) - f(r["net_b"]), r) for r in base]
    line("as reported", [x for x, _ in d], [r["D"] for _, r in d])
    worst = sorted(d, key=lambda t: t[0])[:3]
    print("  most negative paired units:", [(r["symbol"], r["D"], round(x, 1)) for x, r in worst])
    k = [(x, r) for x, r in d if not (r["symbol"] == "RETO" and r["D"] == "2026-12-02")]
    line("drop RETO 12-02", [x for x, _ in k], [r["D"] for _, r in k])
    bot2 = {r["symbol"] for _, r in worst[:2]}
    k = [(x, r) for x, r in d if r["symbol"] not in bot2]
    line(f"drop bottom-2 symbols {sorted(bot2)}", [x for x, _ in k], [r["D"] for _, r in k])
    k = [(x, r) for x, r in d if r["stop_same"] in ("0", "False")]
    line("only units NOT stopped in session (stop_same 0)", [x for x, _ in k], [r["D"] for _, r in k])
    k = [(x, r) for x, r in d if r["same_outcome"] == "open"]
    line("only units GG still held at the close (same_outcome open)", [x for x, _ in k], [r["D"] for _, r in k])
    k = [(x, r) for x, r in d]
    line("symbol-cluster view (as reported)", [x for x, _ in k], [r["symbol"] for _, r in k])
    syms = Counter(r["symbol"] for _, r in d)
    print("  repeated symbols in the paired set:", {s: c for s, c in syms.items() if c > 1})

    print("\nB. Rules 1/2: lift vs P-rand (rule trade - its date's BASE mean) under the slip assumption (OOS, clean, net_a)")
    gb = [r for r in G if r["sample"] == "OOS" and clean(r) and f(r["net_a"]) is not None and f(r["fill_px"])]
    for r in gb:
        r["_x"] = exit_from_net(f(r["fill_px"]), f(r["net_a"]))
    chk = max(abs(net(f(r["fill_px"]), r["_x"]) - f(r["net_a"])) for r in gb)
    print(f"  inversion check max |re-net - net_a| = {chk:.2e}")
    for name, cut in (("G-LIQ1 px_t>=1", 1.0), ("G-LIQ050 px_t>=0.5", 0.5)):
        for slip in (0.01, 0.005, 0.001, 0.0):
            vals = {id(r): net(f(r["fill_px"]), r["_x"], slip=slip) for r in gb}
            bydate = defaultdict(list)
            for r in gb:
                bydate[r["D"]].append(vals[id(r)])
            dm = {d: sum(v) / len(v) for d, v in bydate.items()}
            arm = [r for r in gb if f(r["px_t"]) is not None and f(r["px_t"]) >= cut]
            dd = [vals[id(r)] - dm[r["D"]] for r in arm]
            own = [vals[id(r)] for r in arm]
            print(f"  {name} slip ${slip:.3f}/side: n {len(arm)} own mean {sum(own)/len(own):+.2f} median {med(own):+.2f}"
                  f" | - P-rand {sum(dd)/len(dd):+.2f} date CI {boot(dd, [r['D'] for r in arm])}")

    print("\nC. Stop column: printed stop_same (any in-session touch) vs realised net_a stop-outs (OOS, clean)")
    preds = {
        "BASE": lambda r: True,
        "G-LIQ1": lambda r: (f(r["px_t"]) or 0) >= 1,
        "G-LIQ050": lambda r: (f(r["px_t"]) or 0) >= 0.5,
        "G-INPLAY": lambda r: (f(r["gap_pct"]) or -1e9) >= 5 and (f(r["chg_at_t"]) or -1e9) >= 10,
    }
    for k, p in preds.items():
        a = [r for r in gb if p(r)]
        st = sum(1 for r in a if r["stop_same"] in ("1", "True"))
        lo = sum(1 for r in a if r["same_outcome"] == "loss")
        wst = sum(1 for r in a if r["same_outcome"] == "win" and r["stop_same"] in ("1", "True"))
        print(f"  {k}: n {len(a)} stop_same {st/len(a):.0%} | realised loss (stop) {lo/len(a):.0%} | win then stop touched {wst}")

    print("\nD. S rules with the SF 8% stop applied to net_b (OOS, clean)")
    sb = [r for r in S if r["sample"] == "OOS" and clean(r) and f(r["net_b"]) is not None and f(r["entry_px_raw"])]

    def stopped(r):
        e = f(r["entry_px_raw"])
        return net(e, e * 0.92) if r["stop_same"] in ("1", "True") else f(r["net_b"])
    for k, p in (("BASE", lambda r: True),
                 ("S-INPLAY", lambda r: (f(r["gap_pct"]) or -1e9) >= 5 and (f(r["chg_at_t"]) or -1e9) >= 10),
                 ("S-NOCLIMAX", lambda r: (f(r["clv_d1"]) is not None and f(r["clv_d1"]) <= 0.6) and (f(r["gap_pct"]) or -1e9) > 0)):
        a = [r for r in sb if p(r)]
        line(f"{k} net_b no stop", [f(r["net_b"]) for r in a], [r["D"] for r in a])
        line(f"{k} net_b + 8% stop", [stopped(r) for r in a], [r["D"] for r in a])
        print(f"    dates with exactly one S unit in BASE among the rule's dates: "
              f"{sum(1 for d in {r['D'] for r in a} if sum(1 for x in sb if x['D'] == d) == 1)} of {len({r['D'] for r in a})}")

    print("\nE. Scale-clean drops: why each G / S row fell out (future split vs real defect)")
    for coh, rows in (("G", G), ("S", S)):
        for smp in ("IS", "OOS"):
            rs = [r for r in rows if r["sample"] == smp and not clean(r)]
            known = [r for r in rs if r["split_unchecked"] not in ("True", "1")]
            fut = [r for r in known if f(r["close_d1"]) and f(r["base_px"]) and f(r["base_px"]) / f(r["close_d1"]) < 0.5]
            o = "net_a" if coh == "G" else "net_b"
            v = [f(r[o]) for r in fut if f(r[o]) is not None]
            lab = Counter(r["label"] for r in fut)
            print(f"  {coh} {smp}: dropped {len(rs)}; split list known {len(known)}; base/close_d1 < 0.5 (adjusted for a later"
                  f" reverse split) {len(fut)}, labels {dict(lab)}, mean {o} {sum(v)/len(v) if v else float('nan'):+.2f} (n {len(v)})")


if __name__ == "__main__":
    main(sys.argv[1])
