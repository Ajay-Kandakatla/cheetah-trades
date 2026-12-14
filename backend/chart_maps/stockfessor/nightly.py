"""🎓 Stock Fessor — our own whole-market nightly runner list (2026-12-13, spec stockfessor rev 5 §3.4, WP-2).

HIS 2026-12-13 Q1: "Own nightly list" (B) — a separate whole-market list that keeps running if Gajjala is paused. It
reads NO GG stored doc (no scan, read or runner doc of GG's); only GG's numbers BY NAME (through `rules.SF_LIST_*` /
`SF_RAN_MIN_PCT`), GG's type-verdict function and the 📅 compare `RN._pct`.

One night = ONE grouped-daily pair (day 1 + the market day before it, `adjusted=true`, no OTC) + ONE instrument-type map
→ ONE doc in Mongo `stockfessor_runners` (`_id` = day 1 ISO). A day-1 runner is a name that is
  1. listed — `listed(...)`, the daily-bar form of GG's scanner listing, pinned EQUAL to
     `scripts/gajjala_study.superset` (volume ≥ SF_LIST_MIN_VOLUME and the day's range holds a price that is both in
     [SF_LIST_MIN_PRICE, SF_LIST_MAX_PRICE] and ≥ SF_LIST_MIN_CHANGE_PCT over the prior close; type by GS.type_verdict);
  2. ran — `RN._pct(h, prev_close) >= SF_RAN_MIN_PCT` (the 📅 compare) on the REGULAR-HOURS day bar.
It cannot see a run made only after the close or only in the premarket (the grouped bar is regular hours).

Paper / display only: nothing here pushes, trades, seats or alerts. The Massive key is a request param only and never
reaches a log line; neither does a URL or an exception's text (the exception's TYPE name is logged).
"""
from __future__ import annotations

import argparse
import logging
import math
import sys
from datetime import date, datetime, time, timezone
from typing import Callable, Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import scanner as GS
from chart_maps.gajjala_watch import runners as RN
from chart_maps.stockfessor import rules as SFR
from sepa import levered_etf as LE
from sepa import prices
from sepa import symbols
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.stockfessor.nightly")

COLL = "stockfessor_runners"               # _id = day1 ISO; TTL index on built_at, SF_LIST_TTL_DAYS
DOC_KEYS = ("_id", "day1", "prev_day", "built_at", "complete", "counts", "types_complete", "rows", "v")
ROW_KEYS = ("symbol", "type", "prev_close", "o", "h", "l", "c", "v", "run_pct")
COUNT_KEYS = ("rows", "prev_ok", "vol_ok", "band_ok", "type_ok", "type_unknown", "type_out", "ran")

STATES = ("off", "have", "fetch_failed", "read_fault", "no_db", "written", "write_failed", "dry")   # build() states
_DAY_SEC = 86400


# ── small pure helpers ──────────────────────────────────────────────────────────────────────────────────────────
def _iso(d) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)[:10]


def _fin(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _pos(x) -> Optional[float]:
    v = _fin(x)
    return v if v is not None and v > 0 else None


def _key(key=None) -> str:
    if key is not None:
        return key
    from massive_keys import stocks_key
    return stocks_key() or ""


def _list_from() -> time:
    hh, mm = SFR.SF_LIST_FROM_ET.split(":")
    return time(int(hh), int(mm))


def _is_market_day(d: date) -> bool:
    from catalysts.medical.reaction import is_market_day
    return bool(is_market_day(d))


# ── the fetch (read-only; the key is a param only, never logged) ────────────────────────────────────────────────
def fetch_grouped_day(day, *, adjusted: bool = SFR.SF_LIST_ADJUSTED, http=None, key=None) -> Optional[dict]:
    """ONE grouped-daily GET of `day` -> {symbols.for_yahoo(T): (o, h, l, c, v)}. A bar is kept only when o, h, l, c
    are finite and > 0 and v is finite and >= 0. None on ANY failure (no key, an exception, a non-200, a bad body, an
    empty result). The log line carries the day and the status or the exception TYPE — never the URL, params or key."""
    iso = _iso(day)
    k = _key(key)
    if not k:
        log.warning("stockfessor nightly grouped %s: no stocks key", iso)
        return None
    params = {"adjusted": "true" if adjusted else "false",
              "include_otc": "true" if SFR.SF_LIST_OTC else "false",
              "apiKey": k}
    try:
        h = http or prices._http()
        r = h.get(LE.GROUPED_URL_FMT.format(day=iso), params=params, timeout=LE.HTTP_TIMEOUT_SEC)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor nightly grouped %s: request failed (%s)", iso, type(exc).__name__)
        return None
    status = getattr(r, "status_code", None)
    if status != 200:
        log.warning("stockfessor nightly grouped %s: HTTP %s", iso, status)
        return None
    try:
        body = r.json() or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor nightly grouped %s: bad body (%s)", iso, type(exc).__name__)
        return None
    out: dict = {}
    for it in (body.get("results") or []) if isinstance(body, dict) else []:
        if not isinstance(it, dict):
            continue
        tk = str(it.get("T") or "").strip().upper()
        if not tk:
            continue
        o, hi, lo, c = (_pos(it.get(f)) for f in ("o", "h", "l", "c"))
        v = _fin(it.get("v"))
        if o is None or hi is None or lo is None or c is None or v is None or v < 0:
            continue
        out[symbols.for_yahoo(tk)] = (o, hi, lo, c, v)
    if not out:
        log.warning("stockfessor nightly grouped %s: empty result", iso)
        return None
    return out


# ── the listing rule (== gajjala_study.superset membership) + the 📅 compare ─────────────────────────────────────
def _type_of(sym: str, types: Optional[dict], resolve: Optional[Callable]) -> tuple:
    """(type, verdict) by GS.type_verdict; an unmapped name asks `resolve` (study only), the gajjala_study.type_of
    pattern."""
    ysym = symbols.for_yahoo(sym)
    typ, verdict = GS.type_verdict(ysym, types or {})
    if typ == GC.SCAN_UNKNOWN_TYPE and resolve is not None:
        got = resolve(sym)
        if got:
            typ, verdict = GS.type_verdict(ysym, {ysym: str(got)})
    return typ, verdict


def _stage(sym: str, bar, prev_close, types: Optional[dict], floor_bar=None, resolve=None) -> tuple:
    """(furthest stage reached, type). Stages: "bad" · "prev" (no prior close) · "vol" · "band" · "out" (type) ·
    "ok" / "unknown" (listed). `floor_bar` (study only, the as-traded bar) replaces `bar` for the volume and the
    price-band floors; the change test reads the adjusted `bar` against the adjusted `prev_close` [D4]."""
    try:
        h, l = _fin(bar[1]), _fin(bar[2])
    except (TypeError, IndexError, KeyError):
        return "bad", None
    if h is None or l is None:
        return "bad", None
    prev = _fin(prev_close)
    if prev is None or not prev > 0:
        return "prev", None
    scale = 1.0
    vbar = bar
    if floor_bar is not None:
        try:
            fc, ac = _pos(floor_bar[3]), _pos(bar[3])
        except (TypeError, IndexError, KeyError):
            return "vol", None
        if fc is None or ac is None:
            return "vol", None
        scale = ac / fc                                          # adjusted price per as-traded price, that day
        vbar = floor_bar
    try:
        v = _fin(vbar[4])
    except (TypeError, IndexError, KeyError):
        return "vol", None
    if v is None or v < SFR.SF_LIST_MIN_VOLUME:
        return "vol", None
    lo = max(l, prev * (1 + SFR.SF_LIST_MIN_CHANGE_PCT / 100), SFR.SF_LIST_MIN_PRICE * scale)
    if lo > min(h, SFR.SF_LIST_MAX_PRICE * scale):
        return "band", None
    typ, verdict = _type_of(sym, types, resolve)
    if verdict == "out":
        return "out", typ
    return verdict, typ


def listed(sym: str, bar: tuple, prev_close: float, types: Optional[dict], *,
           floor_bar: Optional[tuple] = None, resolve=None) -> bool:
    """`bar` = (o, h, l, c, v). True when GG's daily-bar listing holds — == `gajjala_study.superset` membership
    (test-pinned): v ≥ SF_LIST_MIN_VOLUME and max(l, prev × (1 + SF_LIST_MIN_CHANGE_PCT/100), SF_LIST_MIN_PRICE) ≤
    min(h, SF_LIST_MAX_PRICE), type by GS.type_verdict (≠ "out"). `floor_bar` (study only, adjusted=false) carries the
    volume and the price floors in as-traded dollars [D4]."""
    return _stage(sym, bar, prev_close, types, floor_bar, resolve)[0] in ("ok", "unknown")


def runners_of(rows: dict, prev_rows: dict, types: Optional[dict], *,
               floor_rows: Optional[dict] = None, resolve=None) -> tuple:
    """PURE -> ([ROW_KEYS dict], {COUNT_KEYS: int}). A runner = `listed(...)` AND `RN._pct(h, prev_close) >=
    SF_RAN_MIN_PCT`. prev_close = prev_rows[sym] close (absent / ≤ 0 → skipped, counted). Rows ordered
    (−run_pct, symbol). `floor_rows` given (study only) → a name absent from it is not listed."""
    counts = {k: 0 for k in COUNT_KEYS}
    out = []
    for sym, bar in (rows or {}).items():
        counts["rows"] += 1
        pb = (prev_rows or {}).get(sym)
        try:
            pc = _fin(pb[3]) if pb is not None else None
        except (TypeError, IndexError, KeyError):
            pc = None
        fb = None if floor_rows is None else floor_rows.get(sym, ())   # () → no as-traded bar → not listed
        stage, typ = _stage(sym, bar, pc, types, fb, resolve)
        if stage in ("bad", "prev"):
            continue
        counts["prev_ok"] += 1
        if stage == "vol":
            continue
        counts["vol_ok"] += 1
        if stage == "band":
            continue
        counts["band_ok"] += 1
        if stage == "out":
            counts["type_out"] += 1
            continue
        counts["type_ok" if stage == "ok" else "type_unknown"] += 1
        o, h, l, c, v = (float(x) for x in bar[:5])
        run = RN._pct(h, pc)
        if run is None or run < SFR.SF_RAN_MIN_PCT:
            continue
        counts["ran"] += 1
        out.append(dict(zip(ROW_KEYS, (sym, typ, pc, o, h, l, c, v, run))))
    out.sort(key=lambda r: (-r["run_pct"], r["symbol"]))
    return out, counts


# ── which day 1 a run builds ───────────────────────────────────────────────────────────────────────────────────
def day_for(now=None) -> date:
    """Today (ET) on a market day at/after SF_LIST_FROM_ET, else KL.prev_market_day(today). A naive `now` is UTC."""
    n = now or datetime.now(timezone.utc)
    if n.tzinfo is None:
        n = n.replace(tzinfo=timezone.utc)
    et = n.astimezone(KL.ET)
    today = et.date()
    if _is_market_day(today) and et.time() >= _list_from():
        return today
    return KL.prev_market_day(today)


# ── Mongo (the levered_etf._db pattern) ─────────────────────────────────────────────────────────────────────────
def _db(db=None):
    if db is not None:
        return db
    try:
        from portfolio.store import _get_db
        return _get_db()
    except Exception as exc:                                    # noqa: BLE001
        log.debug("stockfessor nightly: no mongo (%s)", type(exc).__name__)
        return None


def ensure_indexes(db) -> None:
    """The TTL index on built_at (SF_LIST_TTL_DAYS). Never raises."""
    try:
        db[COLL].create_index("built_at", expireAfterSeconds=int(SFR.SF_LIST_TTL_DAYS) * _DAY_SEC)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor nightly: index (%s)", type(exc).__name__)


def list_for(day1: date, *, db=None) -> tuple:
    """THE reader: (True, doc) · (True, None) when no doc is on file (or no Mongo) · (False, None) on a read fault."""
    d = _db(db)
    if d is None:
        return True, None
    try:
        doc = d[COLL].find_one({"_id": _iso(day1)})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor nightly: list read %s (%s)", _iso(day1), type(exc).__name__)
        return False, None
    return True, (doc if isinstance(doc, dict) else None)


def _default_types(http=None, key=None) -> Callable:
    return lambda: GS.fetch_type_map(http=http, key=key, max_pages=GC.TYPES_MAX_PAGES)


def build(day1: date, *, now=None, db=None, http=None, key=None, fetch_types=None, dry: bool = False) -> dict:
    """ONE night's list -> {"state": one of STATES, "doc": doc | None, "fetches": n}.

    TWO fetch_grouped_day (day1, KL.prev_market_day(day1)) + ONE type map (`fetch_types()` -> (types, complete, ...),
    default GS.fetch_type_map) → runners_of → ONE doc. A failed grouped GET → nothing written ("fetch_failed"). complete
    = both grouped reads ok AND the type map complete; an incomplete map → unknown-type names DROPPED (counted under
    counts.type_unknown), complete False, written, rebuilt by the next run. A complete doc is NEVER overwritten (the
    second run → "have", zero fetches; the write itself is also guarded). `dry` → no Mongo read or write, doc returned."""
    day1 = day1 if isinstance(day1, date) else date.fromisoformat(_iso(day1))
    if not SFR.enabled():
        return {"state": "off", "doc": None, "fetches": 0}
    d = None
    if not dry:
        d = _db(db)
        if d is None:
            return {"state": "no_db", "doc": None, "fetches": 0}
        ok, have = list_for(day1, db=d)
        if not ok:
            return {"state": "read_fault", "doc": None, "fetches": 0}
        if have and have.get("complete") is True:
            return {"state": "have", "doc": have, "fetches": 0}
    prev_day = KL.prev_market_day(day1)
    fetches = 0
    rows = fetch_grouped_day(day1, adjusted=SFR.SF_LIST_ADJUSTED, http=http, key=key)
    fetches += 1
    if rows is None:
        return {"state": "fetch_failed", "doc": None, "fetches": fetches}
    prev_rows = fetch_grouped_day(prev_day, adjusted=SFR.SF_LIST_ADJUSTED, http=http, key=key)
    fetches += 1
    if prev_rows is None:
        return {"state": "fetch_failed", "doc": None, "fetches": fetches}
    ft = fetch_types or _default_types(http, key)
    try:
        got = ft()
        types, types_complete = dict(got[0] or {}), bool(got[1])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor nightly: type map (%s)", type(exc).__name__)
        types, types_complete = {}, False
    fetches += 1
    runners, counts = runners_of(rows, prev_rows, types)
    if not types_complete:
        runners = [r for r in runners if r["type"] != GC.SCAN_UNKNOWN_TYPE]
        counts["ran"] = len(runners)
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    doc = dict(zip(DOC_KEYS, (_iso(day1), _iso(day1), _iso(prev_day), stamp.astimezone(timezone.utc),
                              types_complete, counts, types_complete, runners, SFR.SF_VERSION)))
    if dry:
        return {"state": "dry", "doc": doc, "fetches": fetches}
    ensure_indexes(d)
    try:
        d[COLL].replace_one({"_id": doc["_id"], "complete": {"$ne": True}}, doc, upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        if type(exc).__name__ == "DuplicateKeyError":            # a complete doc landed meanwhile — kept
            return {"state": "have", "doc": None, "fetches": fetches}
        log.warning("stockfessor nightly: list write %s (%s)", doc["_id"], type(exc).__name__)
        return {"state": "write_failed", "doc": doc, "fetches": fetches}
    return {"state": "written", "doc": doc, "fetches": fetches}


# ── CLI (the crontab target: python -m market_hours.gate chart_maps.stockfessor.nightly) ──────────────────────────
def main(argv=None) -> int:
    """[--dry-run] [--day ISO (dry only)]. rules.enabled() False → 0, no fetch. --day without --dry-run → 2."""
    ap = argparse.ArgumentParser(prog="chart_maps.stockfessor.nightly")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--day", default=None)
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.day is not None and not args.dry_run:
        print("stockfessor nightly: --day is for --dry-run only", file=sys.stderr)
        return 2
    if not SFR.enabled():
        print("stockfessor nightly: off")
        return 0
    if args.day is not None:
        try:
            day1 = date.fromisoformat(args.day)
        except ValueError:
            print("stockfessor nightly: --day must be YYYY-MM-DD", file=sys.stderr)
            return 2
    else:
        day1 = day_for()
    res = build(day1, dry=args.dry_run)
    doc = res.get("doc") or {}
    names = " ".join(f"{r['symbol']}{r['run_pct']:+.1f}%" for r in doc.get("rows") or [])
    print(f"stockfessor nightly {_iso(day1)}: {res['state']} complete={doc.get('complete')} "
          f"counts={doc.get('counts')} {names}".rstrip())
    return 0 if res["state"] in ("have", "written", "dry", "off") else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sys.exit(main())
