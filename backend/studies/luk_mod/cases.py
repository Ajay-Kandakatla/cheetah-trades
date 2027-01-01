"""The named-cases table (prereg §7): every bar with its gap, slopes and states, and what the stop line did after each fresh
signal that has resolved. It illustrates; two names prove nothing. Reads a JSON file of daily bars, nothing else.

    python -B -m studies.luk_mod.cases MRNA.json [--symbol MRNA] [--cuts cutpoints.json] [--from 2026-09-01] [--to 2026-12-31]

The file is a list of {"date", "open", "high", "low", "close", "volume"}, on one split basis, completed bars only. Without
--cuts the N, ND and PT arms (gap in daily ranges) are not read, because their limit τ is a cut point.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

from short_term_cross import engine as E
from studies.st_cross.report import num, table

from . import const as K
from . import formula as F
from . import outcomes as O

FROM, TO = "2026-09-01", "2026-12-31"                                 # prereg §7
SHOW = {"S": ("S_bull_conf", "S_bull_early", "S_bear_conf", "S_bear_early", "S_watch"), "N": ("N_bull_conf", "N_bear_conf"),
        "ND": ("ND_bull_conf", "ND_bull_early", "ND_bear_conf", "ND_bear_early", "ND_watch"), "PT": ("PT_bull_conf", "PT_bear_conf"),
        "D": ("D_bull_conf", "D_bear_conf"), "W": ("W_bull_conf", "W_bear_conf")}
WORDS = {"bull_conf": "bull confirmed", "bull_early": "bull early", "bear_conf": "bear confirmed", "bear_early": "bear early", "watch": "watch"}


def load(rows) -> dict:
    """Sorted arrays of the bars with a close; a repeated date is refused, never guessed at."""
    rows = sorted(rows, key=lambda r: str(r["date"])[:10])
    days = [date.fromisoformat(str(r["date"])[:10]) for r in rows]
    if len(set(days)) != len(days):
        raise ValueError("a date is in the file twice")
    col = lambda k: np.array([np.nan if r.get(k) is None else float(r[k]) for r in rows])        # noqa: E731
    bars = {"o": col("open"), "h": col("high"), "l": col("low"), "c": col("close"), "v": col("volume")}
    has = np.isfinite(bars["c"]) & (bars["c"] > 0)
    return {"days": [d for d, ok in zip(days, has) if ok], **{k: a[has] for k, a in bars.items()}}


def read(rows, cuts=None) -> dict:
    """The last clean run of the file, its lines, states and fresh signals."""
    b = load(rows)
    at = np.busday_count(np.array(b["days"][0], dtype="datetime64[D]"), np.array(b["days"], dtype="datetime64[D]")) if b["days"] else []
    a = E.clean_start(at, b["c"])
    b = {k: v[a:] for k, v in b.items()}
    x = F.lines(b["h"], b["l"], b["c"])
    st = F.states(x, (cuts or {}).get("tau"))
    return {**b, "x": x, "st": st, "signals": F.signals(st), "old": F.min_bars_ok(len(b["days"]))}


def stop_trade(r, k, side, h) -> dict:
    """The `stop` line of a signal at bar k. Status: waiting (no next bar) | open | no_stop | ok. A stop that was already hit
    resolves a hold that is not over yet."""
    n, j = len(r["days"]), k + 1
    if j >= n:
        return {"status": "waiting"}
    panel = {f: r[f][None, :] for f in "ohlc"}
    panel["sessions"] = r["days"]
    seen = min(h, n - j)
    stop5 = r["x"]["low5" if side == K.LONG else "high5"][k]
    got = O.hold(panel, 0, j, seen, [], K.RULES, side=side, line="stop", stop5=stop5, atr=r["x"]["atr"][k], k_same=None)
    return {"status": "open"} if got["status"] == "ok" and seen < h and not got["stopped"] else got


def _states(st, signals, k, keys):
    got = [WORDS[s.split("_", 1)[1]] + (" *" if signals[s][k] else "") for s in keys if st[s][k] == F.YES]
    return got[0] if got else ("?" if all(st[s][k] == F.UNKNOWN for s in keys) else "")


def bars_table(r, lo, hi) -> str:
    x, st, rows = r["x"], r["st"], []
    pct = lambda key, k: num(100.0 * x[key][k]) if np.isfinite(x[key][k]) else "?"               # noqa: E731
    for k, d in enumerate(r["days"]):
        if not lo <= d.isoformat() <= hi:
            continue
        rows.append([d.isoformat(), num(r["c"][k], 2, False), num(x["g"][k], 2, False), num(x["G"][k], 2, False),
                     "yes" if st["narrow"][k] == F.YES else "no", *(int(st[q][k]) if np.isfinite(st[q][k]) else "?" for q in ("dwell", "dwell_n")),
                     *(f"{pct(f's{n}_9', k)} / {pct(f's{n}_21', k)}" for n in (1, 3, 5)),
                     *(_states(st, r["signals"], k, keys) for keys in SHOW.values()),
                     "bull" if st["trend_bull"][k] == F.YES else ("bear" if st["trend_bear"][k] == F.YES else "no"),
                     "" if r["old"][k] else f"under {F.MIN_BARS} bars"])
    return table(["day", "close", "gap %", "gap, ranges", "narrowing", "tight of 5, %", "tight of 5, ranges", "slope 1 bar, 9 / 21 %", "3 bars", "5 bars",
                  *SHOW, "50 EMA agrees", ""], rows)


def _result(t, h):
    if t["status"] != "ok":
        return {"waiting": "no next bar yet", "open": "open", "no_stop": "no trade: entry at or through the stop"}.get(t["status"], t["status"])
    how = f"stopped on day {t['held']}" if t["stopped"] else f"close of day {t['held']}"
    return f"{num(t['net'])}% net, {num(t['net'] / t['risk'])} R, {how}"


def signals_table(r, lo, hi) -> str:
    rows = []
    for k, d in enumerate(r["days"]):
        if not lo <= d.isoformat() <= hi or not r["old"][k]:
            continue
        for a in K.ARMS:
            if not r["signals"][a.sig][k]:
                continue
            got = [stop_trade(r, k, a.side, h) for h in K.HORIZONS]
            one = next((t for t in got if "entry" in t), None)
            rows.append([d.isoformat(), a.key, K.SIDE_NAME[a.side] + (", before borrow" if a.side == K.SHORT else ""),
                         num(one["entry"], 2, False) if one else "", num(one["stop"], 2, False) if one else "",
                         *(_result(t, h) for t, h in zip(got, K.HORIZONS))])
    return table(["signal day", "arm", "side", "entry", "stop", *(f"{h} sessions" for h in K.HORIZONS)], rows)


def text(symbol, rows, *, cuts=None, lo=FROM, hi=TO) -> str:
    r = read(rows, cuts)
    if not r["days"]:
        return f"# {symbol}\n\nNo bar with a close in the file.\n"
    tau = (cuts or {}).get("tau")
    return "\n".join([
        f"# {symbol}, {lo} to {hi}", "",
        f"{len(r['days'])} bars in the last clean run, {r['days'][0]} to {r['days'][-1]}. A star marks the first bar of a state: that is "
        "the signal. Illustration only; no word.", "",
        f"Gap limit in ranges: {num(tau, 3, False)}." if tau is not None else "N, ND and PT arms not read: no cutpoints.json was given.", "",
        bars_table(r, lo, hi), "## After each fresh signal, with the stop", "", signals_table(r, lo, hi)])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="luk_mod.cases", description=__doc__.splitlines()[0])
    ap.add_argument("bars")
    ap.add_argument("--symbol")
    ap.add_argument("--cuts")
    ap.add_argument("--from", dest="lo", default=FROM)
    ap.add_argument("--to", dest="hi", default=TO)
    a = ap.parse_args(argv)
    cuts = json.loads(Path(a.cuts).read_text(encoding="utf-8")) if a.cuts else None
    print(text(a.symbol or Path(a.bars).stem, json.loads(Path(a.bars).read_text(encoding="utf-8")), cuts=cuts, lo=a.lo, hi=a.hi))
    return 0


if __name__ == "__main__":
    sys.exit(main())
