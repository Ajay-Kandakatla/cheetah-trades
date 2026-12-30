"""Build one session's list and store it, whole or not at all.

  python -m daily_gainers.build [--session YYYY-MM-DD] [--dry-run] [--rebuild]

Stored bars only, one atomic replace of one doc (`store.put`). Any read fault, any missing piece and any broken invariant is
`failed` with its reason, and the last good list stays as it was. Never touches a watch list, a seat, an alert or an order.
Docs docs/common_watch/daily_gainers_2026_12_29.md."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, time, timezone
from typing import Any, Dict, List, Optional

from daily_gainers import blocks as BL
from daily_gainers import constants as C
from daily_gainers import flags as FL
from daily_gainers import profile as PR
from daily_gainers import rank as RK
from daily_gainers import session as SS
from daily_gainers import sources as SRC
from daily_gainers import store as ST
from daily_gainers.sources import BuildFailed

log = logging.getLogger("daily_gainers.build")
OK_STATES = ("written", "have", "dry")


def _cell(name: str, sym: str, fn, fault):
    """One name's own computation. A fault costs that cell, not the list."""
    try:
        return fn()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: %s of %s failed: %s", name, sym, type(exc).__name__)
        return fault


def _tile(sym: str, df, session: date) -> Optional[dict]:
    """The daily chart on the very bars the blocks and the profile read."""
    from catalysts.medical import reaction as RX
    from common_watch import frames
    noon = datetime.combine(RX.next_market_day(session), time(12, 0), tzinfo=RX.ET)
    return frames.daily_tile(sym, now=noon, lines=[], frames_fn=lambda _: {sym: df})["tile"]


def _fill(rows: List[dict], frames: Dict[str, Any], session: date, *, strict: bool) -> List[dict]:
    """Adds `blocks` and `profile_daily` to each row; returns the tiles."""
    tiles = []
    for r in rows:
        sym, df = r["symbol"], frames.get(r["symbol"])
        r["blocks"] = _cell("order blocks", sym, lambda: BL.read(df, session, r["close"]), BL.empty("error", session))
        no_profile = r["blocks"]["state"] in ("no_bars", "scale_break")
        r["profile_daily"] = None if no_profile else _cell("profile", sym, lambda: PR.daily(df, session), None)
        tile = _cell("daily chart", sym, lambda: _tile(sym, df, session), None) if df is not None else None
        if tile is not None:
            tiles.append({"symbol": sym, "tile": tile})
        elif strict:
            raise BuildFailed(f"tile:{sym}")
    return tiles


def _validate(doc: dict) -> None:
    """The stored doc's invariants. A broken one is a failed build, never a stored list."""
    rows = doc["rows"]
    ok = (len(rows) <= C.TOP_N and [r["rank"] for r in rows] == list(range(1, len(rows) + 1))
          and [RK.order(r) for r in rows] == sorted(RK.order(r) for r in rows))
    if not ok:
        raise BuildFailed("invalid:order")
    held = {h["symbol"] for g in doc["groups"].values() for h in g["rows"]}
    for r in rows:
        if r["bar_state"] not in C.RANKED_STATES or r["flags"]["otc"] == "yes" or r["symbol"] in held:
            raise BuildFailed(f"invalid:{r['symbol']}")
    closes = {r["symbol"]: r["close"] for r in rows}
    for t in doc["tiles"]:
        last = t["tile"]["bars"][-1]
        if last["t"] != doc["session"] or last["c"] != round(closes[t["symbol"]], 4):       # a tile prints 4 decimals
            raise BuildFailed(f"invalid:tile:{t['symbol']}")
    json.dumps(doc, allow_nan=False)


def _doc(session: date, now: datetime, db, http, key) -> dict:
    """Read, rank and assemble. Raises on anything that is not a true state of the data."""
    from catalysts.medical import reaction as RX
    from supply_demand import smc
    prev, grouped = RX.prev_market_day(session), C.GROUPED_ON is True
    if grouped:
        quotes, cov, no_bar = SRC.read_grouped(session, prev, now, http=http, key=key)
    else:
        quotes, cov, no_bar = SRC.read_price_cache(db, session, prev)
    exchanges = FL.load_exchanges(db)
    malformed = cov.pop("bad")
    if cov["both"] == 0:
        raise BuildFailed("no_names")
    if cov["closed"] == 0:
        raise BuildFailed("not_provable")
    if C.MIN_COVERAGE_SHARE is not None and cov["closed"] / cov["both"] < C.MIN_COVERAGE_SHARE:
        raise BuildFailed("coverage")

    levered = FL.load_levered(db, now)
    passing = [q["symbol"] for q in quotes if RK.gate(q, FL.exchange_of(exchanges, q["symbol"]), whole_market=grouped) is None]
    meta = FL.load_meta(passing, session, prev, now, db, exchanges, whole_market=grouped, levered_map=levered)
    got = RK.rank(quotes, meta, exchanges, adjusted_proven=grouped)
    rows, counts = got["ranked"], got["counts"]
    counts["bad"] += malformed
    last = rows[-1] if len(rows) == C.TOP_N else None
    groups = {"not_final": RK.not_final(quotes, meta, exchanges, last, session=session), "split_held": got["split_held"],
              "no_session_bar": ({"total": 0, "rows": []} if grouped
                                 else SRC.moved_without_bar(db, session, no_bar, exchanges))}
    tiles = _fill(rows, SRC.frames_of(db, rows, session, prev, strict=not grouped), session, strict=not grouped)

    stamps = sorted(r["bar_as_of"] for r in rows if r["bar_as_of"])
    thin = not grouped and (cov["closed"] < cov["both"] or cov["no_session_bar"] > 0)
    return {
        "_id": session.isoformat(), "v": C.VERSION, "complete": True, "session": session.isoformat(),
        "prev_session": prev.isoformat(), "built_at": SS._utc(now).astimezone(timezone.utc).isoformat(timespec="seconds"),
        "source": C.SOURCE_GROUPED if grouped else C.SOURCE_CACHE,
        "finality": {"state": C.FINAL if grouped else C.CLOSED, "first_as_of": stamps[0] if stamps else None,
                     "last_as_of": stamps[-1] if stamps else None},
        "coverage": {"state": "thin" if thin else "complete", **cov,
                     "exchange_missing": sum(r["flags"]["otc"] == "unknown" for r in rows),
                     "split_unchecked": sum(r["flags"]["split"]["state"] == "unknown" for r in rows)},
        "rules": {"top_n": C.TOP_N, "min_close": C.MIN_CLOSE, "min_dollar_vol": C.MIN_DOLLAR_VOL,
                  "block_bars": smc.SWEEP_LOOKBACK},
        "levered_map": {"state": levered.get("state"), "as_of": levered.get("as_of")},
        "counts": counts, "rows": rows, "groups": {k: groups[k] for k in C.GROUP_KEYS}, "tiles": tiles}


def build(now: datetime, *, session: Optional[date] = None, db=None, http=None, key=None, dry: bool = False,
          rebuild: bool = False) -> Dict[str, Any]:
    """{"state", "session", ...}: written, have, dry (+ "doc"), thinner, failed (+ "reason"), no_db, not_a_session or
    not_complete. Only `written` changed anything."""
    from catalysts.medical import reaction as RX
    out: Dict[str, Any] = {"state": "failed", "session": session.isoformat() if session else None}
    try:
        session = session or SS.last_completed(now)
        out["session"] = session.isoformat()
        if not RX.is_market_day(session):
            return {**out, "state": "not_a_session"}
        if not dry and SS._utc(now) < SS.build_from(session):
            return {**out, "state": "not_complete"}
        db = db if db is not None else ST.default_db()
        if db is None:
            return {**out, "state": "no_db"}
        ok, held = ST.get(db, session)
        if not ok:
            raise BuildFailed(f"read:{C.COLL}")
        if held and held.get("complete") is True and not rebuild:
            return {**out, "state": "have"}
        doc = _doc(session, now, db, http, key)
        _validate(doc)
        out.update(ranked=len(doc["rows"]), closed=doc["coverage"]["closed"], both=doc["coverage"]["both"])
        if dry:
            return {**out, "state": "dry", "doc": doc}
        return {**out, "state": ST.put(db, doc, rebuild=rebuild)}
    except BuildFailed as exc:
        log.warning("daily gainers %s: failed: %s", out["session"], exc)
        return {**out, "state": "failed", "reason": str(exc)}
    except Exception as exc:                                    # noqa: BLE001 — nothing was written
        log.exception("daily gainers %s: failed", out["session"])
        return {**out, "state": "failed", "reason": f"error:{type(exc).__name__}"}


def run(now: datetime) -> Dict[str, Any]:
    """The nightly callable."""
    return build(now)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m daily_gainers.build")
    ap.add_argument("--session", type=date.fromisoformat, default=None, help="YYYY-MM-DD; default the last closed one")
    ap.add_argument("--dry-run", action="store_true", help="build and print, store nothing")
    ap.add_argument("--rebuild", action="store_true", help="replace a stored list")
    a = ap.parse_args(argv)
    res = build(datetime.now(timezone.utc), session=a.session, dry=a.dry_run, rebuild=a.rebuild)
    doc = res.pop("doc", None)
    print(json.dumps(res))
    for r in (doc or {}).get("rows", []):
        print(f"{r['rank']:>2} {r['symbol']:<6} {r['chg_pct']:+.2f}% {r['close']:g} {r['dollar_vol']:,.0f} "
              f"{r['blocks']['state']}")
    return 0 if res["state"] in OK_STATES else 1


if __name__ == "__main__":                                      # pragma: no cover
    sys.exit(main())
