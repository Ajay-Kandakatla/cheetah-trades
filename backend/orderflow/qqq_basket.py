"""QQQ basket and weights — which tech names stand in for QQQ, and how much each counts.

Ajay 2026-12-07: "But QQQ is based on tech you need to look at major AI and Chip and tech related to stocks to
constitute that". Spec: scratchpad qqqflow/spec.md §3.1 (rev 2). Doc: docs/orderflow/qqq_flow_basket.md.

Weights are Invesco's own QQQ holdings file (the fund's published `percentageOfTotalNetAssets`), pulled once per
trading day through ONE outside-call seam (`_http`, curl_cffi with a Chrome TLS profile — plain requests get HTTP 406).
A live file is accepted only when it sits close to the last good one (`validate_holdings`); otherwise the day runs on
the newest stored file, or on the committed snapshot. A past day is never given a live GET.

Groups come from the house rosters at call time (`sepa.universe.THEME_UNIVERSE`, `supply_demand.sectors.SECTORS`)
plus the EXTRA tuples below (names on no house roster — HIS CALL). A holding in no group is not in the basket and is
listed in `left_out`.
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

log = logging.getLogger("orderflow.qqq_basket")

INDEX_SYMBOL = "QQQ"
BASKET_N = 20                                   # HIS CALL (proposed)
HOLDINGS_URL = ("https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/QQQ/holdings/fund"
                "?idType=ticker&interval=monthly&productType=ETF")
HOLDINGS_HEADERS = {"Accept": "application/json, text/csv, */*",
                    "Referer": "https://www.invesco.com/qqq-etf/en/about.html"}
HOLDINGS_IMPERSONATE = "chrome"
HOLDINGS_TIMEOUT_SEC = 25                       # the value the 12-07 probe used
HOLDINGS_TRIES_PER_DAY = 3                      # MINE (ops)
HOLDINGS_ROWS_TOL = 5                           # MINE (ops) [C9] — equity rows vs the reference file
HOLDINGS_WEIGHT_TOL_PCT = 2.0                   # MINE (ops) [C9] — summed equity weight vs the reference file
EQUITY_TYPE_CODES = ("COM", "ADR", "DRNY")      # every other code in the 12-04 file is cash / future
SNAPSHOT_PATH = Path(__file__).parent / "data" / "qqq_holdings_snapshot.json"
BASKET_COLLECTION = "qqq_flow_basket"           # holdings doc _id = day, never rewritten once source == "live"; tries doc _id = "{day}|tries"
GROUP_ORDER = ("chips", "platforms", "tech")    # first match wins
GROUP_SHOW = ("platforms", "chips", "tech")     # display order
GROUP_LABELS = {"platforms": "🧠 AI / platforms", "chips": "🔌 Chips", "tech": "💻 Other tech"}
CHIPS_EXTRA = ("INTC", "TXN", "QCOM", "ADI")    # HIS CALL — on no house roster
PLATFORMS_EXTRA = ("AAPL", "GOOG", "TSLA")      # HIS CALL
TECH_EXTRA = ("CSCO",)                          # HIS CALL

# The house rosters each group is built from (keys / ids verified 2026-12-07, spec §1.1).
CHIPS_THEMES = ("ai_semis",)
CHIPS_SECTORS = ("ai_chips", "memory_hbm")
PLATFORMS_THEMES: tuple = ()
PLATFORMS_SECTORS = ("ai_software", "cloud_infra")
TECH_THEMES = ("infosec", "data_infra", "cloud_infra", "optical", "ai_infra")
TECH_SECTORS = ("cybersecurity",)

_ET = ZoneInfo("America/New_York")
_TRIES_SUFFIX = "|tries"
_WHY_FETCH_FAILED = "fetch failed"
_WHY_UNPARSABLE = "unparsable"
_NOT_A_REFUSAL = (_WHY_FETCH_FAILED, _WHY_UNPARSABLE)


# ── the ONE outside-call seam ─────────────────────────────────────────────────
def _http(url, *, headers, impersonate, timeout):
    """One GET through curl_cffi with a browser TLS profile. Tests and the conftest replace this name."""
    from curl_cffi import requests as cr
    return cr.get(url, headers=headers, impersonate=impersonate, timeout=timeout)


def _coll():
    """The basket collection, or None (the house "no mongo" path — the hermetic suite refuses MongoClient)."""
    try:
        from pymongo import MongoClient
        url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        c = MongoClient(url, serverSelectionTimeoutMS=2000)
        c.admin.command("ping")
        return c[os.getenv("MONGO_DB", "cheetah")][BASKET_COLLECTION]
    except Exception:
        return None


def _today_et() -> date:
    return datetime.now(_ET).date()


def _as_date(d) -> Optional[date]:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    try:
        return date.fromisoformat(str(d)[:10])
    except Exception:
        return None


# ── holdings ─────────────────────────────────────────────────────────────────
def fetch_holdings_live() -> Optional[dict]:
    """ONE GET through `_http`. None on any failure, a non-200 answer or a body that is not a JSON object."""
    try:
        resp = _http(HOLDINGS_URL, headers=dict(HOLDINGS_HEADERS), impersonate=HOLDINGS_IMPERSONATE,
                     timeout=HOLDINGS_TIMEOUT_SEC)
    except Exception as exc:
        log.warning("qqq_basket: holdings GET failed: %s", type(exc).__name__)
        return None
    if int(getattr(resp, "status_code", 0) or 0) != 200:
        log.warning("qqq_basket: holdings GET answered http %s", getattr(resp, "status_code", None))
        return None
    try:
        doc = resp.json()
    except Exception:
        log.warning("qqq_basket: holdings answer is not JSON")
        return None
    return doc if isinstance(doc, dict) else None


def _weight(v) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def parse_holdings(doc) -> Optional[dict]:
    """Equity rows of an Invesco holdings doc → {"as_of", "n_rows", "weight_sum_pct", "rows"}. None when nothing kept."""
    if not isinstance(doc, dict):
        return None
    raw = doc.get("holdings")
    if not isinstance(raw, list):
        return None
    rows = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        if r.get("securityTypeCode") not in EQUITY_TYPE_CODES:
            continue
        sym = str(r.get("ticker") or "").strip().upper()
        if not sym:
            continue
        w = _weight(r.get("percentageOfTotalNetAssets"))
        if w is None:
            continue
        rows.append({"symbol": sym, "name": r.get("issuerName"), "weight_pct": w,
                     "type": r.get("securityTypeCode")})
    if not rows:
        return None
    rows.sort(key=lambda x: (-x["weight_pct"], x["symbol"]))
    as_of = doc.get("effectiveBusinessDate")
    return {"as_of": str(as_of)[:10] if as_of else None,
            "n_rows": len(rows),
            "weight_sum_pct": round(sum(x["weight_pct"] for x in rows), 6),
            "rows": rows}


def load_snapshot() -> Optional[dict]:
    """The committed 12-04 Invesco file, parsed the same way."""
    try:
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as fh:
            return parse_holdings(json.load(fh))
    except Exception as exc:
        log.warning("qqq_basket: snapshot unreadable: %s", exc)
        return None


def validate_holdings(parsed: dict, day, reference: Optional[dict]) -> Optional[str]:
    """None = the live file is accepted; else the reason of the FIRST bound it fails [C9]."""
    d = _as_date(day)
    as_of = _as_date((parsed or {}).get("as_of")) if (parsed or {}).get("as_of") else None
    if as_of is None or d is None or as_of > d:
        return "as-of after the day"
    if not reference:
        return None
    ref_as_of = _as_date(reference.get("as_of")) if reference.get("as_of") else None
    if ref_as_of is not None and ref_as_of <= d and as_of < ref_as_of:
        return "as-of went backward"
    n, ref_n = int(parsed.get("n_rows") or 0), int(reference.get("n_rows") or 0)
    if abs(n - ref_n) > HOLDINGS_ROWS_TOL:
        return f"rows {n} vs {ref_n}"
    x, ref_x = float(parsed.get("weight_sum_pct") or 0.0), float(reference.get("weight_sum_pct") or 0.0)
    if round(abs(x - ref_x), 6) > HOLDINGS_WEIGHT_TOL_PCT:          # round: float noise only, never a bound
        return f"weight {x:.2f} vs {ref_x:.2f}"
    return None


def _holdings_of(doc: dict, source: str, note: Optional[str]) -> dict:
    return {"as_of": doc.get("as_of"), "n_rows": doc.get("n_rows"), "weight_sum_pct": doc.get("weight_sum_pct"),
            "rows": list(doc.get("rows") or []), "source": source, "note": note}


def _newest_stored(coll, d_iso: str, *, as_of_cap: bool) -> Optional[dict]:
    q = {"_id": {"$lt": d_iso}, "source": "live"}
    if as_of_cap:
        q["as_of"] = {"$lte": d_iso}
    try:
        for doc in coll.find(q).sort("_id", -1).limit(1):
            return doc
    except Exception as exc:
        log.warning("qqq_basket: stored holdings read failed: %s", exc)
    return None


def _refusal_text(why: str, d: date, t: date) -> str:
    """'today's file refused: …' on the day itself; 'file refused: …' when the day read is not today."""
    return (f"today's file refused: {why}" if d == t else f"file refused: {why}")


def _refused_note(coll, d_iso: str, d: date, t: date) -> Optional[str]:
    """The day's refused-file reason, read back from the '{day}|tries' doc (a Mongo read, never a GET), so every
    later read of the day carries it, not only the call that refused. Read from `last_refused`, which only a refused
    file sets and a later failed GET / unparsable body never clears (fix 2026-12-07). A tries doc with no
    `last_refused` (written before that fix) falls back to `last_why` when it is a refusal reason."""
    try:
        tries = coll.find_one({"_id": d_iso + _TRIES_SUFFIX}) or {}
    except Exception as exc:
        log.warning("qqq_basket: tries read failed: %s", exc)
        return None
    why = tries.get("last_refused")
    if not why:
        why = tries.get("last_why")
        if not why or why in _NOT_A_REFUSAL:
            return None
    return _refusal_text(why, d, t)


def _count_try(coll, d_iso: str, why: str, *, refused: bool = False) -> None:
    sets = {"last_why": why, "last_at": int(time.time())}
    if refused:
        sets["last_refused"] = why
    try:
        coll.update_one({"_id": d_iso + _TRIES_SUFFIX}, {"$inc": {"n": 1}, "$set": sets}, upsert=True)
    except Exception as exc:
        log.warning("qqq_basket: tries write failed: %s", exc)


def holdings_for(day, *, allow_fetch: bool = True, today=None) -> dict:
    """The holdings that stand for `day` [C2, C9]: stored doc of the day → (today only) one live GET → newest earlier
    stored doc → committed snapshot. Adds "source" ("live" | "stored" | "snapshot") and "note"."""
    d = _as_date(day)
    d_iso = d.isoformat()
    t = _as_date(today) if today is not None else _today_et()
    coll = _coll()
    note = None

    if coll is not None:
        # 1. the doc stored for the day, if it is point in time
        try:
            doc = coll.find_one({"_id": d_iso})
        except Exception as exc:
            log.warning("qqq_basket: holdings read failed: %s", exc)
            doc = None
        if doc and doc.get("rows") and doc.get("as_of") and str(doc["as_of"]) <= d_iso:
            return _holdings_of(doc, doc.get("source") or "live", None)

        # 2. ONE live GET — today only, under the day's try budget
        if allow_fetch and d == t:
            try:
                tries = coll.find_one({"_id": d_iso + _TRIES_SUFFIX}) or {}
            except Exception:
                tries = None
            if tries is not None and int(tries.get("n") or 0) < HOLDINGS_TRIES_PER_DAY:
                body = fetch_holdings_live()
                parsed = parse_holdings(body) if body is not None else None
                if body is None:
                    _count_try(coll, d_iso, _WHY_FETCH_FAILED)
                elif parsed is None:
                    _count_try(coll, d_iso, _WHY_UNPARSABLE)
                else:
                    reference = _newest_stored(coll, d_iso, as_of_cap=False) or load_snapshot()
                    why = validate_holdings(parsed, d, reference)
                    if why is None:
                        rec = {"source": "live", "fetched_at": int(time.time()), "as_of": parsed["as_of"],
                               "n_rows": parsed["n_rows"], "weight_sum_pct": parsed["weight_sum_pct"],
                               "rows": parsed["rows"]}
                        try:
                            coll.update_one({"_id": d_iso}, {"$setOnInsert": rec}, upsert=True)
                        except Exception as exc:
                            log.warning("qqq_basket: holdings write failed: %s", exc)
                        return _holdings_of(rec, "live", None)
                    _count_try(coll, d_iso, why, refused=True)
                    log.warning("qqq_basket: %s holdings file refused: %s", d_iso, why)
                    note = _refusal_text(why, d, t)

        # the day has no live doc: an earlier refusal of the day still reaches the weights text
        if note is None:
            note = _refused_note(coll, d_iso, d, t)

        # 3. the newest earlier stored doc that is point in time
        doc = _newest_stored(coll, d_iso, as_of_cap=True)
        if doc and doc.get("rows"):
            return _holdings_of(doc, "stored", note)

    # 4. the committed snapshot
    snap = load_snapshot()
    if snap is None:
        return {"as_of": None, "n_rows": 0, "weight_sum_pct": 0.0, "rows": [], "source": "snapshot", "note": note}
    return _holdings_of(snap, "snapshot", note)


# ── groups ───────────────────────────────────────────────────────────────────
def _group_sets() -> dict:
    """{group: set(symbols)} from the house rosters at call time + the EXTRA tuples. Sets may overlap; `group_of`
    resolves by GROUP_ORDER."""
    from sepa.universe import THEME_UNIVERSE
    from supply_demand.sectors import SECTORS
    sectors = {s["id"]: s.get("sp_tickers") or [] for s in SECTORS}      # a list of DICTS [C13]

    def build(themes, secs, extra):
        out = set()
        for k in themes:
            out.update(THEME_UNIVERSE[k])
        for k in secs:
            out.update(sectors[k])
        out.update(extra)
        return {str(s).upper() for s in out}

    return {"chips": build(CHIPS_THEMES, CHIPS_SECTORS, CHIPS_EXTRA),
            "platforms": build(PLATFORMS_THEMES, PLATFORMS_SECTORS, PLATFORMS_EXTRA),
            "tech": build(TECH_THEMES, TECH_SECTORS, TECH_EXTRA)}


def _group_in(sets: dict, symbol: str) -> Optional[str]:
    s = str(symbol or "").upper()
    for g in GROUP_ORDER:
        if s in sets[g]:
            return g
    return None


def group_of(symbol: str) -> Optional[str]:
    return _group_in(_group_sets(), symbol)


# ── basket ───────────────────────────────────────────────────────────────────
def _sessions_between(a: date, b: date) -> int:
    """Market days strictly between a and b (a < b)."""
    from catalysts.medical.reaction import next_market_day
    k, n = 0, next_market_day(a)
    while n < b:
        k += 1
        n = next_market_day(n)
    return k


def build_basket(holdings: dict, day, n: int = BASKET_N) -> dict:
    """Walk the rows by weight, keep the first `n` that have a group."""
    from catalysts.medical.reaction import prev_market_day
    d = _as_date(day)
    sets = _group_sets()
    rows = sorted(holdings.get("rows") or [], key=lambda x: (-float(x["weight_pct"]), x["symbol"]))
    picked, ungrouped = [], []
    for r in rows:
        g = _group_in(sets, r["symbol"])
        if g is None:
            ungrouped.append(r)
        elif len(picked) < n:
            picked.append((r, g))
    covered = sum(float(r["weight_pct"]) for r, _ in picked)
    names = [{"symbol": r["symbol"], "group": g, "weight_pct": float(r["weight_pct"]),
              "w": (float(r["weight_pct"]) / covered) if covered > 0 else 0.0} for r, g in picked]
    groups = {}
    for g in GROUP_SHOW:
        mem = [x for x in names if x["group"] == g]
        groups[g] = {"label": GROUP_LABELS[g], "symbols": [x["symbol"] for x in mem],
                     "weight_pct": round(sum(x["weight_pct"] for x in mem), 6)}
    lightest = min((x["weight_pct"] for x in names), default=None)
    left_out = ([{"symbol": r["symbol"], "weight_pct": float(r["weight_pct"])} for r in ungrouped
                 if float(r["weight_pct"]) > lightest] if lightest is not None else [])

    as_of = _as_date(holdings.get("as_of")) if holdings.get("as_of") else None
    lookahead = bool(as_of is not None and as_of > d)
    fresh = bool(as_of is not None and not lookahead and as_of >= prev_market_day(d))
    sessions_old = None if (as_of is None or lookahead) else (_sessions_between(as_of, d) if as_of < d else 0)
    source, note = holdings.get("source"), holdings.get("note")

    text = (f"weights: Invesco QQQ holdings as of {as_of.strftime('%m-%d') if as_of else 'unknown'} · "
            f"{len(names)} names = {covered:.1f}% of QQQ")
    if not fresh and not lookahead and sessions_old is not None:
        text += f" · {sessions_old} sessions old"
    if source == "snapshot":
        text += " · committed snapshot"
    if lookahead:
        text += " · NOT point in time (weights newer than the day)"
    if note:
        text += f" · {note}"

    return {"as_of": as_of.isoformat() if as_of else None, "source": source, "note": note, "fresh": fresh,
            "lookahead": lookahead, "sessions_old": sessions_old, "n": len(names), "names": names,
            "groups": groups, "covered_weight_pct": round(covered, 6), "left_out": left_out, "text": text}


def basket_for(day, *, allow_fetch: bool = True, today=None) -> dict:
    return build_basket(holdings_for(day, allow_fetch=allow_fetch, today=today), day)
