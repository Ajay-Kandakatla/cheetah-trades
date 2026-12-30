"""Short-Term Cross: the heavy read of the view, in its own short process (2026-12-30, spec st_cross rev 2 §3.9, WP-3).

`python -m short_term_cross.build --as-of 2026-12-29` prints ONE JSON line on stdout and logs on stderr. `tab.cached_or_start`
starts it: thousands of names would stall the API, which is one process. No schedule and nothing stored: the answer lives in
the API's memory. Research only, not measured. Never a push, an order, a gate or a rank on another board.

READS ONLY, one read of each kind, never one per name and never a provider request:
  the stocks on file with their type   `bnf_universe.scan_source`
  saved daily bars                     `sector_undercuts_build._saved_bars` (one find, every stock and QQQ)
  splits on file                       `undercut_run.stored_splits` (one find)
  company names of the listed rows     `fallen_catalysts.company_profiles` (one find)
Any of them failing is an error, never an empty list.

THE RULES ARE THE STUDY'S: who counts, the restart rule, the crosses, the facts, the pullback and the arms all come from
`engine.py`, the industry from `groups.json`. One drop is the view's own: a name whose saved bars miss a split
(`ema_reads.split_reason`) is left out and counted; the study reads such a name with the split applied. Who counts is read at
the last close. The industry median of a cross day is taken over the names that counted on THAT day.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np

from . import engine as E
from . import vendor as V

log = logging.getLogger("short_term_cross.build")

INDEX = "QQQ"
WINDOW = V.CROSS_WINDOW_SESSIONS
HERE = Path(__file__).resolve().parent
GROUPS, CUTPOINTS = HERE / "groups.json", HERE / "cutpoints.json"
CUT_KEYS = ("slope_min", "spread_max")
DROPS = ("type", "price", "dollar_volume", "short", "shell", "no_bars", "stale", "split_unreadable")
AT_CROSS_KEYS = ("pair", "ema", "slope", "both_rising", "all_rising", "spread_pct", "spread_back_pct", "spread_state", "macd_line",
                 "macd_state", "vs_qqq", "vs_industry")
NO_READ = "a saved read failed"
NO_BARS = "no stock has the bar of that session on file"
NOT_READ = {"state": E.UNKNOWN, "i": None, "touch_i": None, "failing": []}


# ── the study's cut points ─────────────────────────────────────────────────────────────────────────────────────
def cuts() -> Optional[dict]:
    """{"x930": {"slope_min", "spread_max"}, "x921": {…}} from the study's cutpoints.json. None = not set: the file is not
    there, cannot be read, or lacks one of the four numbers."""
    try:
        got = json.loads(CUTPOINTS.read_text(encoding="utf-8"))
        out = {pair: {k: V._num(got[pair][k]) for k in CUT_KEYS} for pair in E.PAIRS}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("cut points not read: %s", type(exc).__name__)
        return None
    return None if any(x is None for c in out.values() for x in c.values()) else out


def params(cut: Optional[dict]) -> dict:
    return {"fast": E.CROSS_FAST, "slow": E.CROSS_SLOW, "slow_alt": E.CROSS_SLOW_ALT, "k": E.K, "rs_sessions": E.RS_SESSIONS,
            "window": WINDOW, "cuts": cut}


# ── the four reads ─────────────────────────────────────────────────────────────────────────────────────────────
def _universe() -> dict:
    from chart_maps.bnf_universe import scan_source
    return scan_source()


def _frames(symbols) -> dict:
    from chart_maps.luk.sector_undercuts_build import _saved_bars
    return _saved_bars(symbols)


def _splits(symbols) -> dict:
    from chart_maps.luk.undercut_run import stored_splits
    return stored_splits(symbols)


def _names(symbols) -> dict:
    """{SYM: name}. Raises when the store cannot be read."""
    from chart_maps.fallen_catalysts import company_profiles
    from sepa.prices import _get_mongo
    coll = _get_mongo()
    if coll is None:
        raise RuntimeError("the store is not reachable")
    return {s: p["name"] for s, p in company_profiles(symbols, db=coll.database).items()}


# ── one name ───────────────────────────────────────────────────────────────────────────────────────────────────
class Name(NamedTuple):
    """Closed bars of one name, oldest first. `sess` = each bar's session number; `runs` = its clean runs."""
    bars: tuple                                                 # open, high, low, close, volume
    days: list
    sess: np.ndarray
    dollars: np.ndarray
    runs: list


def market_days(first: date, last: date) -> np.ndarray:
    """The sessions from `first` to `last` as day ordinals, on the house calendar."""
    from catalysts.medical.reaction import is_market_day
    span = (first + timedelta(days=k) for k in range((last - first).days + 1))
    return np.array([d.toordinal() for d in span if is_market_day(d)], dtype=np.int64)


def session_numbers(sessions: np.ndarray, days) -> np.ndarray:
    return np.searchsorted(sessions, [d.toordinal() for d in days], side="right") - 1


def name_of(df, days, sessions: np.ndarray) -> Optional[Name]:
    """The printed bars only, as the study reads them: a bar with no finite positive close is no bar, a missing volume is no
    dollars. None when no bar is left."""
    raw = df[["open", "high", "low", "close", "volume"]].to_numpy(dtype=np.float64)
    real = np.isfinite(raw[:, 3]) & (raw[:, 3] > 0)
    if not real.any():
        return None
    bars = tuple(raw[real].T)
    kept = [d for d, ok in zip(days, real.tolist()) if ok]
    sess = session_numbers(sessions, kept)
    return Name(bars, kept, sess, bars[3] * np.nan_to_num(bars[4]), E.clean_runs(sess, bars[3]))


def _run_of(n: Name, j: int) -> tuple:
    return next(r for r in n.runs if r[0] <= j < r[1])


def adv50(n: Name, j: int) -> float:
    """Mean dollar volume of the last 50 bars of the clean run through bar `j`; of all of them in a shorter run, which
    `cohort_reason` then calls short."""
    lo = max(_run_of(n, j)[0], j - V.AVG_VOL_WINDOW + 1)
    return float(n.dollars[lo:j + 1].mean())


def reason_at(n: Name, j: int, group) -> Optional[str]:
    return E.cohort_reason(True, float(n.bars[3][j]), adv50(n, j), j - _run_of(n, j)[0], group)


def return_at(n: Name, session: int, group=None, *, cohort: bool) -> Optional[float]:
    """The 21-session return at the close of `session`. None without that bar, across a restart, or (with `cohort`) when the
    name did not count that day."""
    j = int(np.searchsorted(n.sess, session))
    if j >= n.sess.size or n.sess[j] != session or (cohort and reason_at(n, j, group) is not None):
        return None
    a, z = _run_of(n, j)
    return E.trailing_return(n.bars[3][a:z], j - a)


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────
def crosses_of(n: Name) -> Optional[dict]:
    """The crosses to show at the last bar, on the last clean run: {"start", "s", "shown", "pull"}. None = nothing to list.

    A cross is shown while its EMA9 is still over that slow EMA and it is at most WINDOW sessions old; an older 9 × 30 cross
    also while its first healthy pullback is that recent. `shown` indexes the run."""
    a, z = n.runs[-1]
    run, sess, last = [x[a:z] for x in n.bars], n.sess[a:z], z - a - 1
    s = E.series(run[3])
    fresh = lambda i: i is not None and int(sess[last] - sess[i]) < WINDOW                      # noqa: E731
    standing = {}
    for pair, slow in E.PAIRS.items():
        fast_now, slow_now = s[f"ema{E.CROSS_FAST}"][last], s[f"ema{slow}"][last]
        over = fast_now is not None and slow_now is not None and fast_now > slow_now
        ups = E.up_crosses(s, slow) if over else []
        standing[pair] = ups[-1] if ups else None
    pull = NOT_READ
    if standing["x930"] is not None:
        pull = E.first_pullback(*run, s, E.CROSS_SLOW, standing["x930"], last)
    keep = fresh(standing["x930"]) or (pull["state"] == E.SIGNAL and fresh(pull["i"]))
    shown = {"x930": standing["x930"] if keep else None, "x921": standing["x921"] if fresh(standing["x921"]) else None}
    if all(i is None for i in shown.values()):
        return None
    return {"start": a, "s": s, "shown": shown, "pull": pull if keep else NOT_READ}


def row_of(symbol: str, n: Name, got: dict, group, qqq: dict, medians: dict, cut) -> dict:
    """One served row. `qqq` = {session: its 21-session return}, `medians` = {session: {industry: median}}. The name comes
    later, from one read for every row."""
    a, s, pull = got["start"], got["s"], got["pull"]
    last = len(n.days) - 1
    stamp = lambda i: {"date": n.days[a + i].isoformat(), "ago": int(n.sess[last] - n.sess[a + i])}  # noqa: E731
    closes = n.bars[3][a:]
    read = {}
    for pair, i in got["shown"].items():
        if i is not None:
            session = int(n.sess[a + i])
            read[pair] = E.facts(s, closes, i, E.PAIRS[pair], qqq.get(session), medians.get(session, {}).get(group))
    held = {k: x for pair in read for k, x in E.arms(read[pair], pull if pair == "x930" else None, cut).items()}
    at = read["x930" if "x930" in read else "x921"]
    return {"symbol": symbol, "name": None, "industry": group, "close": float(closes[-1]), "adv50": adv50(n, last),
            "adr20": V.adr_pct(n.bars[1][a:], n.bars[2][a:]),
            "crosses": {pair: None if i is None else stamp(i) for pair, i in got["shown"].items()},
            "at_cross": {k: at[k] for k in AT_CROSS_KEYS},
            "pullback": {"state": pull["state"], **({"date": None, "ago": None} if pull["i"] is None else stamp(pull["i"])),
                         "failing": pull["failing"]},
            "arms": [arm for arm in E.ARMS if held.get(arm) is True], "aggressive": E.filters(at, cut)["fast"]}


def order_key(row: dict) -> tuple:
    """Newest cross, then the EMA9 slope high to low, then the symbol. Not a measured order."""
    return (min(x["ago"] for x in row["crosses"].values() if x), -row["at_cross"]["slope"][E.CROSS_FAST], row["symbol"])


# ── the entry ──────────────────────────────────────────────────────────────────────────────────────────────────
def _error(text: str, as_of: date) -> dict:
    return {"error": text, "as_of": as_of.isoformat()}


def build(as_of: date, *, universe_fn=None, frames_fn=None, splits_fn=None, names_fn=None) -> dict:
    """The list of one closed session, or {"error": text}. Every read can be injected."""
    from chart_maps.ema_reads import ET, split_reason
    from chart_maps.luk.sector_undercuts_build import _closed, _days
    groups, cut = json.loads(GROUPS.read_text(encoding="utf-8")), cuts()
    try:
        source = (universe_fn or _universe)()
        symbols, coverage = [r["symbol"] for r in source["all_results"]], source["bnf_coverage"]
        want = sorted({*symbols, INDEX})
        frames = (frames_fn or _frames)(want)
        splits = (splits_fn or _splits)(want)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("not read: %s", type(exc).__name__)
        return _error(NO_READ, as_of)

    dropped = {**dict.fromkeys(DROPS, 0), "type": coverage["excluded_type"] + coverage["unknown_type"]}
    first = min((m["frame"].index[0].date() for m in frames.values()), default=as_of)
    sessions = market_days(min(first, as_of), as_of)

    def closed_name(symbol):
        """(name, None) or (None, why it cannot be read)."""
        got = _closed(frames.pop(symbol, None), as_of)
        if got["closed"] is None or len(got["closed"]) == 0:
            return None, "no_bars"
        if split_reason(got["closed"], splits.get(symbol)):
            return None, "stale" if got["as_of"] != as_of else "split_unreadable"
        n = name_of(got["closed"], _days(got["closed"]), sessions)
        return n, None if n is not None else "no_bars"

    index, _ = closed_name(INDEX)
    names, rows, current, restarted = {}, [], 0, 0
    for symbol in symbols:
        n, why = closed_name(symbol)
        if n is not None:
            names[symbol] = n                                   # a name that is stale today still counted on its own days
            last = len(n.days) - 1
            why = "stale" if n.days[last] != as_of else reason_at(n, last, groups.get(symbol))
        current += why not in ("no_bars", "stale")
        if why is not None:
            dropped[why] += 1
            continue
        restarted += len(n.runs) > 1
        got = crosses_of(n)
        if got:
            rows.append((symbol, got))
    if not current:
        return _error(NO_BARS, as_of)

    needed = sorted({int(names[s].sess[g["start"] + i]) for s, g in rows for i in g["shown"].values() if i is not None})
    grouped = {s: n for s, n in names.items() if groups.get(s) not in (None, E.SHELL)}
    medians = {d: E.group_medians({s: return_at(n, d, groups[s], cohort=True) for s, n in grouped.items()}, groups) for d in needed}
    qqq = {d: None if index is None else return_at(index, d, cohort=False) for d in needed}
    out = sorted((row_of(s, names[s], g, groups.get(s), qqq, medians, cut) for s, g in rows), key=order_key)
    try:
        called = (names_fn or _names)([r["symbol"] for r in out])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("company names not read: %s", type(exc).__name__)
        return _error(NO_READ, as_of)
    for r in out:
        r["name"] = called.get(r["symbol"]) or None
    counts = {"scanned": coverage["cached_symbols"], "listed": len(out),
              **{pair: sum(r["crosses"][pair] is not None for r in out) for pair in E.PAIRS},
              "pullback": sum(r["pullback"]["state"] == E.SIGNAL for r in out),
              "no_industry": sum(r["industry"] is None for r in out), "restarted": restarted, "dropped": dropped}
    return {"as_of": as_of.isoformat(), "built_at": datetime.now(ET).isoformat(timespec="seconds"),
            "index_ok": index is not None and index.days[-1] == as_of, "params": params(cut), "counts": counts, "rows": out}


def main(argv=None) -> int:
    from chart_maps.luk.sector_undercuts_build import _plain
    p = argparse.ArgumentParser()
    p.add_argument("--as-of", type=date.fromisoformat, required=True)
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    t0 = time.time()
    with contextlib.redirect_stdout(sys.stderr):                # a stray print must not reach the one line below
        entry = build(a.as_of)
        line = json.dumps(_plain(entry), allow_nan=False)
    log.info("%s rows, %d bytes in %.1f s", len(entry.get("rows") or []), len(line), time.time() - t0)
    print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
