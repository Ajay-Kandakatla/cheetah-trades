"""Audit + one-shot refetch of the stored daily bars of the scan names
(2026-12-19, spec section 3.4 / D4). Sibling of `repair_cache_corruption.py`.

PREREQUISITE: deploy the prices.py fix FIRST (stored-window floor, day-matched
overwrite, closed-day settle). This module calls `prices.grouped_daily` and
relies on `load_prices` storing at least two years; run on the old code it
would leave a hole that any 1-year reader re-opens.

Run AFTER the deploy, in the cron container, as a module:

    python -m sepa.repair_price_history --scope scan --json /tmp/pricefix_before.json
    python -m sepa.repair_price_history --scope scan --apply --json /tmp/pricefix_after.json

What it does
- `audit`: ONE Mongo find over the scope's docs plus one grouped-daily read per
  closed day; counts docs too short for a 12-month return, docs whose first bar
  starts after the 2-year window edge, and stored bars whose volume / OHLC
  differ from Massive's final bar. Zero writes.
- `repair` (`--apply` only): `load_prices(sym, REPAIR_PERIOD, force=True)` per
  target, single thread, `--sleep` apart — the app's own refresh path. It
  stops itself once more than `MAX_FAIL_FRAC` of the asked names failed.

This module holds NO network code and NO cache write of its own: every engine
is looked up on `sepa.prices` at CALL time, so it imports (and its tests run)
whether or not the prices.py change is in the tree yet.

The before / after table shows the refetch worked. It is not the proof of the
code fix — the three weekday reads after the deploy are.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from sepa import prices, scanner, universe, symbols
from sepa.dual_momentum import LOOKBACKS
from catalysts.medical.reaction import prev_market_day

ET = ZoneInfo("America/New_York")

# Derived, never typed: a 12-month return needs LOOKBACKS["return_12m"] + 1 bars.
SHORT_BARS = LOOKBACKS["return_12m"] + 1
# Must equal prices.DEFAULT_PERIOD (pinned by the main-session integration test).
REPAIR_PERIOD = "2y"
# The DM-ahead study's cut — a REPORT number, it gates nothing.
REPORT_CUT_BARS = 335
# A report / target cut, not a rule: a 2y fetch can start a long weekend
# after the window edge.
HEAD_SLACK_DAYS = 7
# One trading week; older days were rewritten by the weekend's full refetch.
DEFAULT_DAYS = 5
# Must equal prices._SETTLE_VOL_EPS / prices._SETTLE_PX_EPS (main-session pin).
VOL_EQ_SHARES = 1.0
PX_EQ = 1e-6
# The `vol_lower_gt1pct` column's own name: stored volume lower than final by
# more than 1 % of final. A report column, gates nothing.
VOL_LOWER_REPORT_FRAC = 0.01
DEFAULT_SLEEP_SEC = 0.25
# A run-safety stop for THIS script (rev 1's "stop at 5% failed"); gates
# nothing in the app.
MAX_FAIL_FRAC = 0.05

PROOF_SENTENCE = ("This table shows the refetch worked. It is not the proof of "
                  "the code fix - the three weekday reads are.")

_OHLC = ("open", "high", "low", "close")


class _Stop(Exception):
    """A planned FAILED exit; its text is printed after 'FAILED '."""


# ---------------------------------------------------------------------------
# clock
# ---------------------------------------------------------------------------
def _now_et() -> datetime:
    return datetime.now(ET)


def _as_et(now) -> datetime:
    if now is None:
        return _now_et()
    ts = pd.Timestamp(now)
    if ts.tzinfo is None:
        ts = ts.tz_localize(ET)
    return ts.tz_convert(ET).to_pydatetime()


# ---------------------------------------------------------------------------
# scope
# ---------------------------------------------------------------------------
def _norm(syms: Iterable) -> list[str]:
    if isinstance(syms, str):
        syms = syms.split(",")
    return sorted({str(s).strip().upper() for s in (syms or []) if s and str(s).strip()})


def _scan_symbols() -> set:
    scan = scanner.load_latest() or {}
    out = {r.get("symbol") for r in (scan.get("all_results") or []) if isinstance(r, dict)}
    out |= {f.get("symbol") for f in (scan.get("permanent_failures") or []) if isinstance(f, dict)}
    out.add("SPY")
    return {s for s in out if s}


def scope_symbols(scope: str = "scan", symbols=None) -> list[str]:
    """`symbols` overrides; `"scan"` (default) = last scan's all_results +
    permanent_failures + SPY; `"universe"` = scan + the broad universe.
    Upper-cased, de-duplicated, sorted."""
    if symbols:
        return _norm(symbols)
    if scope == "scan":
        return _norm(_scan_symbols())
    if scope == "universe":
        return _norm(_scan_symbols() | set(universe.load_universe("broad") or []))
    raise ValueError(f"unknown scope {scope!r}")


def closed_days(n: int, now=None) -> list[str]:
    """The last `n` market days BEFORE today ET, oldest first, ISO strings."""
    d = _as_et(now).date()
    out = []
    for _ in range(max(0, int(n))):
        d = prev_market_day(d)
        out.append(d.isoformat())
    return sorted(out)


# ---------------------------------------------------------------------------
# audit (read-only)
# ---------------------------------------------------------------------------
def _frame(bars) -> pd.DataFrame:
    """The `_mongo_get` reshaping of one doc's bars, sorted."""
    df = pd.DataFrame(bars)
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")[["open", "high", "low", "close", "volume"]].sort_index()


def _num(x) -> float:
    """A finite float or ValueError (the doc then lands in `bad`)."""
    v = float(x)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("non-finite bar field")
    return v


def _is_midnight(ts) -> bool:
    ts = pd.Timestamp(ts)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts.hour == 0 and ts.minute == 0 and ts.second == 0 and ts.microsecond == 0


def _empty_day(ok: bool) -> dict:
    return {"ok": bool(ok), "compared": 0, "snapshot_bars": 0, "vol_lower": 0,
            "vol_lower_gt1pct": 0, "vol_equal": 0, "vol_higher": 0, "ohlc_diff": 0}


def _read_final(final_for, day: str):
    try:
        got = final_for(day)
        fmap, ok = got
    except Exception:  # noqa: BLE001 — a failed read is reported as ok False
        return {}, False
    return (fmap or {}), bool(ok)


def audit(coll, syms, days, *, final_for=None, exclude=(), now=None) -> dict:
    """Read-only audit of the stored bars of `syms` over the closed `days`.

    ONE find (whole `bars`), `len(days)` calls of `final_for` (default
    `prices.grouped_daily`), zero writes. Every list in the result is sorted
    and the whole dict is JSON-safe.
    """
    syms = _norm(syms)
    days = [d.isoformat() if isinstance(d, date) else str(d) for d in (days or [])]
    et = _as_et(now)
    if final_for is None:
        final_for = prices.grouped_daily
    day_index = prices._day_index
    period_days = prices.PERIOD_DAYS[REPAIR_PERIOD]

    utc_today = pd.Timestamp(et.astimezone(timezone.utc).date())
    edge = utc_today - pd.Timedelta(days=period_days) + pd.Timedelta(days=HEAD_SLACK_DAYS)

    finals = {}
    by_day = {}
    for day in days:
        fmap, ok = _read_final(final_for, day)
        finals[day] = (fmap, ok)
        by_day[day] = _empty_day(ok)

    docs = list(coll.find({"symbol": {"$in": syms}}, {"_id": 0, "symbol": 1, "bars": 1}))

    bars_n: dict = {}
    short_12m, under_cut, window_short, mismatch, bad = set(), set(), set(), set(), set()
    day_keys = {day: pd.Timestamp(day) for day in days}

    for doc in docs:
        sym = str(doc.get("symbol") or "").upper()
        if not sym:
            continue
        bars = doc.get("bars") or []
        n = len(bars)
        bars_n[sym] = n
        if n < SHORT_BARS:
            short_12m.add(sym)
        if n < REPORT_CUT_BARS:
            under_cut.add(sym)
        if n == 0:
            window_short.add(sym)
            continue
        try:
            df = _frame(bars)
            keys = day_index(df)
            if keys[0] > edge:
                window_short.add(sym)
            wire = symbols.for_massive(symbols.resolve(sym))
            pos_of = {k: i for i, k in enumerate(keys)}
            for day in days:
                pos = pos_of.get(day_keys[day])
                if pos is None:
                    continue
                row_ts = df.index[pos]
                stored = df.iloc[pos]
                cnt = by_day[day]
                if _is_midnight(row_ts):
                    cnt["snapshot_bars"] += 1
                fmap, ok = finals[day]
                if not ok:
                    continue
                final = fmap.get(wire)
                if not final:
                    continue
                sv, fv = _num(stored["volume"]), _num(final["volume"])
                px_diff = any(abs(_num(stored[k]) - _num(final[k])) > PX_EQ for k in _OHLC)
                cnt["compared"] += 1
                dv = sv - fv
                if abs(dv) <= VOL_EQ_SHARES:
                    cnt["vol_equal"] += 1
                elif dv < 0:
                    cnt["vol_lower"] += 1
                    if (fv - sv) > VOL_LOWER_REPORT_FRAC * fv:
                        cnt["vol_lower_gt1pct"] += 1
                else:
                    cnt["vol_higher"] += 1
                if px_diff:
                    cnt["ohlc_diff"] += 1
                if abs(dv) > VOL_EQ_SHARES or px_diff:
                    mismatch.add(sym)
        except Exception:  # noqa: BLE001 — one bad doc never stops the audit
            bad.add(sym)

    excl = set(_norm(exclude))
    union = window_short | mismatch
    return {
        "as_of": et.isoformat(),
        "scope_n": len(syms),
        "docs_n": len(bars_n),
        "no_doc": sorted(set(syms) - set(bars_n)),
        "bars_n": {k: int(bars_n[k]) for k in sorted(bars_n)},
        "short_12m": sorted(short_12m),
        "under_report_cut": sorted(under_cut),
        "window_short": sorted(window_short),
        "by_day": {d: by_day[d] for d in sorted(by_day)},
        "mismatch_syms": sorted(mismatch),
        "bad": sorted(bad),
        "excluded": sorted(union & excl),
        "targets": sorted(union - excl),
    }


# ---------------------------------------------------------------------------
# repair (the app's own refresh path)
# ---------------------------------------------------------------------------
def repair(targets, *, sleep: float = DEFAULT_SLEEP_SEC, limit: Optional[int] = None,
           max_fail_frac: float = MAX_FAIL_FRAC, load=None, sleeper=time.sleep) -> dict:
    """`load(sym, REPAIR_PERIOD, force=True)` per target, in order, `sleeper`
    between names. None / empty / an exception = failed, carry on. After each
    failure: failed > max_fail_frac * asked → aborted, no further name."""
    if load is None:
        load = prices.load_prices
    todo = list(targets or [])
    if limit is not None:
        todo = todo[: max(0, int(limit))]
    asked = len(todo)
    refetched, failed_syms = [], []
    aborted = False
    for i, sym in enumerate(todo):
        if i:
            sleeper(sleep)
        ok = False
        try:
            df = load(sym, REPAIR_PERIOD, force=True)
            ok = df is not None and len(df) > 0
        except Exception:  # noqa: BLE001 — counted, the loop goes on
            ok = False
        if ok:
            refetched.append(sym)
            continue
        failed_syms.append(sym)
        if len(failed_syms) > max_fail_frac * asked:
            aborted = True
            break
    return {"asked": asked, "refetched": len(refetched), "refetched_syms": refetched,
            "failed": len(failed_syms), "failed_syms": failed_syms, "aborted": aborted}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------
def _table(before: dict, after: Optional[dict]) -> list[str]:
    cols = ["before"] + (["after"] if after is not None else [])
    rows = [("short_12m (< %d bars)" % SHORT_BARS, "short_12m"),
            ("under_report_cut (< %d bars)" % REPORT_CUT_BARS, "under_report_cut"),
            ("window_short", "window_short"),
            ("targets", "targets")]
    out = ["| | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for label, key in rows:
        vals = [str(len(before.get(key) or []))]
        if after is not None:
            vals.append(str(len(after.get(key) or [])))
        out.append(f"| {label} | " + " | ".join(vals) + " |")
    for day in sorted(before.get("by_day") or {}):
        for key in ("vol_lower", "vol_lower_gt1pct", "ohlc_diff"):
            b = before["by_day"][day]
            vals = [str(b[key]) if b["ok"] else "no final"]
            if after is not None:
                a = (after.get("by_day") or {}).get(day) or _empty_day(False)
                vals.append(str(a[key]) if a["ok"] else "no final")
            out.append(f"| {day} {key} | " + " | ".join(vals) + " |")
    return out


def _print_report(before: dict, after: Optional[dict], rep: Optional[dict],
                  regained: Optional[list], still: Optional[list]) -> None:
    print(f"price history audit — as of {before.get('as_of')}; scope {before.get('scope_n')} names, "
          f"{before.get('docs_n')} stored docs, {len(before.get('no_doc') or [])} without a doc")
    for line in _table(before, after):
        print(line)
    if rep is not None:
        print(f"refetch: asked {rep['asked']}, refetched {rep['refetched']}, failed {rep['failed']}"
              + (f" ({', '.join(rep['failed_syms'])})" if rep["failed_syms"] else "")
              + (", ABORTED" if rep["aborted"] else ""))
    if regained is not None:
        print(f"regained a 12m window: {len(regained)}")
    if still is not None:
        print(f"still_window_short (younger than the window): {', '.join(still) if still else 'none'}")
    if before.get("excluded"):
        print(f"excluded: {', '.join(before['excluded'])}")
    print(PROOF_SENTENCE)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m sepa.repair_price_history",
                                description="Audit (and with --apply refetch) stored daily bars.")
    p.add_argument("--scope", choices=("scan", "universe"), default="scan")
    p.add_argument("--symbols", default=None, help="A,B — overrides --scope")
    p.add_argument("--days", type=int, default=DEFAULT_DAYS)
    p.add_argument("--sleep", type=float, default=DEFAULT_SLEEP_SEC)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--max-fail-frac", type=float, default=MAX_FAIL_FRAC)
    p.add_argument("--exclude-from", default=None,
                   help="JSON of an earlier run; its still_window_short is excluded")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--allow-open", action="store_true")
    p.add_argument("--json", default=None)
    return p


def _read_exclude(path: str) -> list[str]:
    try:
        with open(path) as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise _Stop(f"exclude-from: no file {path}")
    except Exception as exc:  # noqa: BLE001
        raise _Stop(f"exclude-from: unreadable {path} ({type(exc).__name__})")
    if not isinstance(data, dict) or not isinstance(data.get("still_window_short"), list):
        raise _Stop(f"exclude-from: no still_window_short list in {path}")
    return _norm(data["still_window_short"])


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    out: dict = {"args": vars(args), "before": None, "repair": None, "after": None,
                 "still_window_short": None, "regained_12m": None, "status": None}
    line = "FAILED interrupted"
    rc = 1
    try:
        exclude = _read_exclude(args.exclude_from) if args.exclude_from else []
        now = _as_et(None)
        if args.apply and not args.allow_open:
            session = prices.trade_session(now)
            if session != "closed":
                raise _Stop(f"refused: session is {session}")
        coll = prices._get_mongo()
        if coll is None:
            raise _Stop("no mongo")
        syms = scope_symbols(args.scope, symbols=args.symbols)
        if not syms:
            raise _Stop("no symbols in scope (no scan file?)")
        days = closed_days(args.days, now)

        before = audit(coll, syms, days, exclude=exclude, now=now)
        out["before"] = before
        if not args.apply:
            _print_report(before, None, None, None, None)
            line = (f"DONE audit-only: {len(before['targets'])} targets of {before['scope_n']} names "
                    f"({len(before['short_12m'])} short_12m, {len(before['window_short'])} window_short, "
                    f"{len(before['mismatch_syms'])} mismatch)")
            rc = 0
        else:
            rep = repair(before["targets"], sleep=args.sleep, limit=args.limit,
                         max_fail_frac=args.max_fail_frac)
            out["repair"] = rep
            if rep["aborted"]:
                _print_report(before, None, rep, None, None)
                raise _Stop(f"aborted: {rep['failed']} of {rep['asked']} refetches failed")
            after = audit(coll, syms, days, exclude=exclude, now=now)
            out["after"] = after
            regained = sorted(set(before["short_12m"]) - set(after["short_12m"]))
            still = sorted(set(rep["refetched_syms"]) & set(after["window_short"]))
            out["regained_12m"] = regained
            out["still_window_short"] = still
            _print_report(before, after, rep, regained, still)
            line = (f"DONE applied: refetched {rep['refetched']} of {rep['asked']}, "
                    f"failed {rep['failed']}, regained 12m {len(regained)}, "
                    f"still_window_short {len(still)}")
            rc = 0
    except _Stop as exc:
        line, rc = f"FAILED {exc}", 1
    except Exception as exc:  # noqa: BLE001
        line, rc = f"FAILED {type(exc).__name__}: {prices._scrub_key(exc)}", 1
    finally:
        out["status"] = line
        if args.json:
            try:
                with open(args.json, "w") as fh:
                    json.dump(out, fh, indent=1, default=str)
            except Exception as exc:  # noqa: BLE001
                line, rc = f"FAILED json write: {type(exc).__name__}: {prices._scrub_key(exc)}", 1
        print(line, flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
