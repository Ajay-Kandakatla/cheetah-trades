"""What is known about a ranked name besides its price: exchange, split check, leverage, deal. Unknown is a state of its own,
shown amber on the row; it is never read as "no" (spec 3.3, C5 + C6). Stored reads only. A read that does not answer raises
`BuildFailed`; a leverage map that is missing or stale is not a fault, its answer is then "unknown"."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from daily_gainers import constants as C
from daily_gainers import session as SS
from daily_gainers.sources import BuildFailed, day_words, rows_of, share_key

FUND_TEXT = "Leveraged or inverse fund"
WARN, MUTED = "warn", "muted"


def load_exchanges(db) -> Dict[str, str]:
    from catalysts import promo_curate
    rows = rows_of(db, promo_curate.COLL, {"exchange": {"$nin": [None, ""]}}, {"exchange": 1})
    return {str(r["_id"]).upper(): r["exchange"] for r in rows}


def exchange_of(exchanges: Dict[str, str], sym: str) -> Optional[str]:
    """The exchange on file under the name's own spelling, else under the dash one."""
    return exchanges.get(sym) or exchanges.get(share_key(sym))


def otc_flag(exchange: Optional[str], *, whole_market: bool = False) -> str:
    """"yes" | "no" | "unknown". No exchange on file is "unknown", never "no". `whole_market`: that list leaves OTC out."""
    if whole_market:
        return "no"
    if exchange in C.OTC_EXCHANGES:
        return "yes"
    return "no" if exchange in C.LISTED_EXCHANGES else "unknown"


# ── leverage ─────────────────────────────────────────────────────────────────────────────────────────────────────
def etf_index(levered_map: dict) -> Optional[Dict[str, dict]]:
    """{ETF: its item} of a ready map; None when the map is missing or stale."""
    if levered_map.get("state") != "ready":
        return None
    return {str(it["etf"]).upper(): {**it, "underlying": u}
            for u, items in (levered_map.get("by_underlying") or {}).items() for it in items}


def levered_flag(sym: str, *, etf_index: Optional[Dict[str, dict]], etf_info: Optional[dict], ref_type: Optional[str]) -> dict:
    """{"state": "yes"|"no"|"unknown", "text"}. `etf_index` None = the map cannot be used: a "no" is then not given."""
    from chart_maps.gajjala import constants as GC
    hit = (etf_index or {}).get(share_key(sym))
    if hit:
        return {"state": "yes", "text": f"{float(hit['factor']):g}x {hit['direction']} {hit['underlying']}"}
    info = etf_info or {}
    category = str(info.get("category") or "")
    if category.startswith(C.LEVERED_CATEGORY_PREFIXES):
        return {"state": "yes", "text": FUND_TEXT}
    if etf_index is not None:
        fund_ok = info.get("is_etf") is True and category and not category.startswith("Trading--")
        if info.get("is_etf") is False or ref_type in (GC.SCAN_INSTRUMENT_TYPES or ()) or fund_ok:
            return {"state": "no", "text": None}
    return {"state": "unknown", "text": None}


# ── splits ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _split_row(r: dict) -> Optional[dict]:
    from common_watch.frames import num
    a, b = num(r.get("split_from")), num(r.get("split_to"))
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return {"execution_date": str(r["execution_date"])[:10], "split_from": r["split_from"], "split_to": r["split_to"]}


def split_flag(doc: Optional[dict], session: date, prev: date) -> dict:
    """{"state": "none_in_window"|"in_window"|"unknown", "checked_on", "last_split"} for the window (prev, session].
    Clean only when the stored check was read on the session's ET day or later, reaches back to `prev` and dates every row."""
    from catalysts.medical import reaction as RX
    sp = (doc or {}).get("splits")
    sp = sp if isinstance(sp, dict) else {}
    rows = [r for r in sp.get("rows") or [] if isinstance(r, dict)]
    dated = [(SS.day_of(r.get("execution_date")), r) for r in rows]
    read_at = RX.as_et(sp.get("read_at")) if sp.get("status") == "ok" else None
    past = sorted((x for x in dated if x[0] is not None and x[0] <= session), key=lambda x: x[0])
    since = SS.day_of(sp.get("since"))
    if any(d > prev for d, _ in past):
        state = "in_window"
    elif (read_at is not None and read_at.date() >= session and since is not None and since <= prev
          and all(d is not None for d, _ in dated)):
        state = "none_in_window"
    else:
        state = "unknown"
    return {"state": state, "checked_on": read_at.date().isoformat() if read_at else None,
            "last_split": _split_row(past[-1][1]) if past else None}


def split_words(row: dict) -> str:
    """"Reverse split 1-for-10 on 11-19" / "Split 4-for-1 on 11-19"."""
    a, b = float(row["split_from"]), float(row["split_to"])
    return f"{'Reverse split' if a > b else 'Split'} {b:g}-for-{a:g} on {day_words(SS.day_of(row['execution_date']))}"


# ── chips ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _chip(key: str, text: str, tone: str, title: Optional[str] = None) -> dict:
    return {"key": key, "text": text, "tone": tone, "title": title}


def exchange_chips(otc: str) -> List[dict]:
    return [_chip("exchange", C.CHIP_EXCHANGE, WARN)] if otc == "unknown" else []


def chips(flags: dict, *, adjusted_proven: bool = False) -> List[dict]:
    """The row's chips, in the served order. `adjusted_proven` = the whole-market source, the only one whose closes may be
    called adjusted across a split."""
    from common_watch.frames import deal_blocks
    out, split, lev = exchange_chips(flags["otc"]), flags["split"], flags["levered"]
    if split["state"] == "unknown":
        on = SS.day_of(split["checked_on"])
        out.append(_chip("split", C.CHIP_SPLIT, WARN, f"Last split check on file: {day_words(on)}" if on else None))
    if split["state"] == "in_window" and adjusted_proven:
        out.append(_chip("split_window", "Split in window, adjusted closes", WARN))
    if lev["state"] == "yes":
        out.append(_chip("levered", lev["text"] if lev["text"] == FUND_TEXT else f"Leveraged: {lev['text']}", WARN))
    elif lev["state"] == "unknown":
        out.append(_chip("levered", C.CHIP_LEVERAGE, WARN))
    if deal_blocks(flags["deal"]):
        out.append(_chip("deal", flags["deal"]["text"], WARN))
    if split["last_split"]:
        out.append(_chip("last_split", split_words(split["last_split"]), MUTED))
    return out


# ── all of it, for the names that passed the price gates ─────────────────────────────────────────────────────────
def load_levered(db, now: datetime) -> dict:
    from sepa import levered_etf
    m = levered_etf.load(now=now, db=db, ensure=False)
    if m.get("state") == "error":
        raise BuildFailed(f"read:{levered_etf.COLL}")
    return m


def load_meta(symbols, session: date, prev: date, now: datetime, db, exchanges: Dict[str, str], *,
              whole_market: bool = False, levered_map: Optional[dict] = None) -> Dict[str, Any]:
    """{SYM: {otc, levered, split, deal, instrument}}: the `flags` of a row."""
    from common_watch.frames import deal_of
    from sepa import deal_status
    from short_interest import share_basis
    syms = sorted(set(symbols))
    index = etf_index(levered_map if levered_map is not None else load_levered(db, now))
    keys = sorted({k for s in syms for k in (s, share_key(s))})
    basis = {d["_id"]: d for d in rows_of(db, share_basis.SB_COLL, {"_id": {"$in": keys}},
                                          {"splits": 1, "ref.type": 1, "ref.status": 1})}
    infos = {d["_id"]: d.get("payload") for d in rows_of(db, "etf_info_cache", {"_id": {"$in": keys}},
                                                         {"payload.is_etf": 1, "payload.category": 1})}
    try:
        deals = deal_status.load()
    except Exception as exc:                                    # noqa: BLE001
        raise BuildFailed("read:deals") from exc
    out = {}
    for sym in syms:
        basis_doc, info = basis.get(sym) or basis.get(share_key(sym)), infos.get(sym) or infos.get(share_key(sym))
        ref = (basis_doc or {}).get("ref")
        ref_type = ref.get("type") if isinstance(ref, dict) and ref.get("status") == "ok" else None
        info = info if isinstance(info, dict) else None
        deal = deal_of(sym, now, deals)
        out[sym] = {
            "otc": otc_flag(exchange_of(exchanges, sym), whole_market=whole_market),
            "levered": levered_flag(sym, etf_index=index, etf_info=info, ref_type=ref_type),
            "split": split_flag(basis_doc, session, prev),
            "deal": {"status": deal["status"], "text": deal["text"]},
            "instrument": ref_type or ("ETF" if info and info.get("is_etf") is True else None)}
    return out
