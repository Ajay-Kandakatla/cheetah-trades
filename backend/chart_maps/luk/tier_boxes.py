"""🥇 Luk tier boxes — Leading / Mediocre / Lagging, by sector (Ajay via Dot 2026-12-28).

The ask: "three visual boxes on the Luk page and Luk section of the shared Watch List: Leading / Mediocre / Lagging,
organized by sector/theme (sector ETF context alongside its member stocks)".

DISPLAY ONLY. No rank, gate, flag, push, order, write or fetch. A box is a label on a row (`tiers.tier_of`, the daily
LC.LUK_TIER_EMAS close rule), never a side and never an entry. The 9 / 21 / 50 cluster is timing context and is not
part of this rule.

ONE ENGINE PER CONCEPT
  tier                 `chart_maps.luk.tiers.tier_of` on `daily.facts_from_frame` of the saved CLOSED daily bars
  closed-bar proof     `sepa.short_term.bars.load` / `closed` (one find, no fetch, no write)
  split read           `sepa.short_term.cross.split_read` over `sepa.short_term.build.load_splits` (read only)
  sector / industry    `companies.store.get_many_cached` (overrides already applied)
  sector ETF           `rotation.tracker.SECTOR_ETF` (a sector with no entry has no ETF; never a fallback fund)
  theme                `sepa.universe.theme_for`

NAMES. The retained Luk lists: the newest saved `luk_screens` doc (Pre-market / Leader / Potent). The weekly observer's
persistent roster is not deployed; `roster` in the payload says so, and `assemble(names=…)` takes any list, so the
roster replaces the source without touching the rest.

NEVER FORCED. A name is placed only when its last closed bar is the expected closed session, its history is long
enough for both EMAs and no split problem is read. Everything else is listed under `not_placed` with its reason.
A close exactly on an EMA is Mediocre by `tier_of` and carries `boundary`.

THE FOUR READS (2026-12-28). Each placed name and each sector ETF also carries `reads`: the daily and, apart, the
weekly 9 / 21 / 50 facts of `chart_maps.ema_reads` (Location, Slope, Order, Compression). They are facts beside the
row. They never enter `tier_of`, the box, the order of names or anything else here.

PRIOR TIER. Only what is stored: the newest `luk_daily` facts of the name dated before its current as-of. None stored
→ None, never recomputed.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Callable, Iterable, Optional
from zoneinfo import ZoneInfo

from chart_maps.luk import constants as LC
from chart_maps.luk import tiers as T

log = logging.getLogger(__name__)
ET = ZoneInfo("America/New_York")

TITLE = "🥇 Luk tiers by sector"
BOX_LABEL = {T.LEAD: "Leading", T.MEDIOCRE: "Mediocre", T.LAG: "Lagging"}
NO_SECTOR = "No sector on file"
SOURCE_KEY = "luk_screens"
LIST_LABEL = {"premarket": "Pre-market", "leader": "Leader", "potent": "Potent"}
LISTS = tuple(LIST_LABEL)

# reasons a name is NOT placed (never a guess)
NO_BARS, NOT_CLOSED, STALE, SHORT, SPLIT = "no_bars", "no_closed_bar", "stale", "short_history", "split_questionable"
REASON_TEXT = {
    NO_BARS: "no saved daily bars",
    NOT_CLOSED: "no bar proven closed",
    STALE: "last closed bar is older than the expected session",
    SHORT: "history too short for both EMAs",
    SPLIT: "split questionable",
}
REASONS = tuple(REASON_TEXT)
OFF = {"state": "off"}
PAYLOAD_KEYS = ("state", "title", "as_of", "rule_text", "timing_note", "order_note", "focus_n", "source", "roster",
                "coverage", "boxes", "not_placed", "sector_etfs", "fault_text")
ROW_KEYS = ("symbol", "tier", "close", "ema50", "ema150", "vs50_pct", "vs150_pct", "boundary", "as_of", "lists",
            "sector", "industry", "theme", "prior_tier", "prior_as_of", "direction", "split_checked", "reason",
            "reason_text", "reads")
_ORDER = {T.LAG: 0, T.MEDIOCRE: 1, T.LEAD: 2}


def _lo_hi() -> tuple:
    lo, hi = LC.LUK_TIER_EMAS
    return int(lo), int(hi)


def rule_text() -> str:
    lo, hi = _lo_hi()
    return (f"Daily close against the {lo} and {hi} EMA. Leading = above both. Lagging = below both. "
            f"Mediocre = between them, or exactly on either line.")


TIMING_NOTE = "The 9 / 21 / 50 EMA cluster is timing context. It is not part of this tier."
ORDER_NOTE = ("Inside a sector, names keep the order of the saved lists. Sectors with more names come first. "
              "This is not a ranking and not a signal to buy or short.")
ROSTER_NOTE = {"state": "not_deployed",
               "text": "The weekly observer roster is not deployed. Names come from the saved Luk lists only."}


# ── the expected closed session (one clock, shared with the EMA reads) ─────────────────────────────────────────
def expected_session(now: datetime) -> date:
    from chart_maps.ema_reads import expected_session as _es
    return _es(now)


# ── one name ───────────────────────────────────────────────────────────────────────────────────────────────────
def _r(x, dp=4):
    v = T._num(x)
    return None if v is None else round(v, dp)


def _pct(close, ema):
    c, e = T._num(close), T._num(ema)
    if c is None or e is None or e <= 0:
        return None
    return round((c / e - 1.0) * 100.0, 2)


def boundary_of(close, ema50, ema150) -> Optional[str]:
    """Which EMA the close sits EXACTLY on (the same decimal compare as `tier_of`), else None."""
    from chart_maps.gajjala.ledger import _D
    c, a, b = T._num(close), T._num(ema50), T._num(ema150)
    if c is None or a is None or b is None:
        return None
    lo, hi = _lo_hi()
    on = [str(n) for n, e in ((lo, a), (hi, b)) if _D(c) == _D(e)]
    return f"exactly on the {' and '.join(on)} EMA" if on else None


def _blank(sym: str) -> dict:
    row = dict.fromkeys(ROW_KEYS)
    row.update(symbol=sym, lists=[], split_checked=False, reads=_reads_unknown(REASON_TEXT[NO_BARS]))
    return row


def read_name(sym: str, meta: Optional[dict], expected: date, *, splits=None, splits_read: bool = False) -> dict:
    """One name's row from its saved daily bars. `splits` = its rows on file (None = none on file); `splits_read`
    False = the split store was not read at all. Placed only when `reason` is None."""
    from chart_maps.luk import daily as D
    from sepa.short_term import bars as SB
    row = _blank(sym)
    if not meta or meta.get("frame") is None or len(meta["frame"]) == 0:
        return _why(row, NO_BARS)
    got = SB.closed(meta, as_of=expected)
    df = got.get("closed")
    if df is None or len(df) == 0 or got.get("as_of") is None:
        return _why(row, NOT_CLOSED, got.get("reason"))
    row["as_of"] = got["as_of"].isoformat()
    facts = D.facts_from_frame(df) or {}
    row.update(close=_r(facts.get("close")), ema50=_r(facts.get("ema50")), ema150=_r(facts.get("ema150")))
    row.update(vs50_pct=_pct(row["close"], row["ema50"]), vs150_pct=_pct(row["close"], row["ema150"]))
    part = got.get("partial")
    if isinstance(part, dict) and str(part.get("date") or "")[:10] == expected.isoformat():
        return _why(row, NOT_CLOSED, f"the {expected.isoformat()} bar is on file but not proven closed")
    if got["as_of"] < expected:
        return _why(row, STALE, f"last closed bar {row['as_of']}, expected {expected.isoformat()}")
    sp = _split(df, splits)
    row["split_checked"] = bool(splits_read) and not sp["unreadable"]
    if sp["unreadable"]:
        return _why(row, SPLIT, sp["reason"])
    from chart_maps import ema_reads as ER
    row["reads"] = ER.from_closed(got, splits=splits)           # the 9 / 21 / 50 facts: never part of the tier below
    tier = T.tier_of(facts.get("close"), facts.get("ema50"), facts.get("ema150"))
    if tier is None:
        return _why(row, SHORT, f"{len(df)} closed bars, {_lo_hi()[1]} needed")
    row.update(tier=tier, boundary=boundary_of(facts.get("close"), facts.get("ema50"), facts.get("ema150")))
    return row


def _why(row: dict, reason: str, detail=None) -> dict:
    text = REASON_TEXT[reason] + (f" ({detail})" if detail else "")
    row.update(tier=None, reason=reason, reason_text=text)
    if reason != SHORT:                                         # a short history still has the reads it can prove
        row["reads"] = _reads_unknown(text)
    return row


def _reads_unknown(why: str) -> dict:
    from chart_maps import ema_reads as ER
    return {ER.DAILY: ER.unknown(why), ER.WEEKLY: ER.unknown(why, basis=ER.WEEKLY)}


def _split(df, splits) -> dict:
    """`cross.split_read` over the whole closed frame: a split cliff, or a split on file the bars are not adjusted
    for. A read that cannot run is unreadable, never clean."""
    try:
        from sepa.short_term import cross as CR
        return CR.split_read(CR.Bars(df), 0, list(splits or []))
    except Exception as exc:                                    # noqa: BLE001
        return {"unreadable": True, "reason": f"split read failed ({type(exc).__name__})", "possible": []}


def prior_of(sym: str, as_of: Optional[str], prior_docs: Iterable[dict]) -> tuple:
    """(prior tier, its as-of) — the newest STORED `luk_daily` facts of `sym` dated before `as_of`. Nothing stored,
    or no usable tier → (None, None)."""
    best = None
    for d in prior_docs or ():
        f = d.get("facts") if isinstance(d, dict) else None
        if not isinstance(f, dict) or str(d.get("symbol") or "").upper() != sym:
            continue
        t, a = f.get("tier"), str(f.get("as_of") or "")[:10]
        if t not in T.TIERS or not a or (as_of and a >= as_of):
            continue
        if best is None or a > best[1]:
            best = (t, a)
    return best or (None, None)


def direction_of(prior: Optional[str], now: Optional[str]) -> Optional[str]:
    if prior not in _ORDER or now not in _ORDER:
        return None
    return "same" if prior == now else ("up" if _ORDER[now] > _ORDER[prior] else "down")


# ── the payload (pure) ─────────────────────────────────────────────────────────────────────────────────────────
def names_of(screens_doc: Optional[dict]) -> list:
    """[(SYM, [lists])] in saved-list order (Pre-market, Leader, Potent; each by its saved row order), one per name."""
    order, lists = [], {}
    for key in LISTS:
        for r in (screens_doc or {}).get(key) or []:
            s = str((r or {}).get("symbol") or "").strip().upper() if isinstance(r, dict) else ""
            if not s:
                continue
            if s not in lists:
                lists[s] = []
                order.append(s)
            if key not in lists[s]:
                lists[s].append(key)
    return [(s, lists[s]) for s in order]


def _etf_row(etf: str, meta, expected: date, splits, splits_read: bool) -> dict:
    r = read_name(etf, meta, expected, splits=splits, splits_read=splits_read)
    return {"etf": etf, "tier": r["tier"], "tier_text": BOX_LABEL.get(r["tier"]), "close": r["close"],
            "ema50": r["ema50"], "ema150": r["ema150"], "vs50_pct": r["vs50_pct"], "vs150_pct": r["vs150_pct"],
            "boundary": r["boundary"], "as_of": r["as_of"], "reason": r["reason"], "reason_text": r["reason_text"],
            "reads": r["reads"]}


def assemble(names, frames: dict, expected: date, *, companies: Optional[dict] = None,
             splits: Optional[dict] = None, prior_docs=None, source: Optional[dict] = None,
             sector_etf: Optional[dict] = None, theme_fn: Optional[Callable] = None) -> dict:
    """The payload from already-read inputs. `names` [(SYM, [lists])]; `frames` {SYM: {frame, cached_at}} (members
    AND sector ETFs); `splits` {SYM: rows} or None when the split store was not read."""
    lo, hi = _lo_hi()
    etf_map = dict(sector_etf or {})
    comp = companies or {}
    splits_read = splits is not None
    sp = splits or {}
    rows = []
    for sym, lists in names:
        row = read_name(sym, frames.get(sym), expected, splits=sp.get(sym), splits_read=splits_read)
        c = comp.get(sym) if isinstance(comp.get(sym), dict) else {}
        sector = str(c.get("sector") or "").strip() or None
        row.update(lists=list(lists), sector=sector, industry=str(c.get("industry") or "").strip() or None,
                   theme=(theme_fn(sym) if theme_fn else None))
        pt, pa = prior_of(sym, row["as_of"], prior_docs)
        row.update(prior_tier=pt, prior_as_of=pa, direction=direction_of(pt, row["tier"]))
        rows.append(row)

    etfs = {}
    for sector in sorted({r["sector"] for r in rows if r["sector"]}):
        etf = etf_map.get(sector)
        if etf:
            etfs[sector] = _etf_row(etf, frames.get(etf), expected, sp.get(etf), splits_read)

    boxes = []
    for tier in (T.LEAD, T.MEDIOCRE, T.LAG):
        groups: dict = {}
        for r in rows:
            if r["tier"] == tier:
                groups.setdefault(r["sector"] or NO_SECTOR, []).append(r)
        secs = []
        for sector in sorted(groups, key=lambda s: (s == NO_SECTOR, -len(groups[s]), s)):
            e = etfs.get(sector)
            secs.append({"sector": sector, "etf": e["etf"] if e else None, "etf_tier": e["tier"] if e else None,
                         "etf_tier_text": e["tier_text"] if e else None,
                         "etf_as_of": e["as_of"] if e else None,
                         "etf_reason_text": e["reason_text"] if e else
                         (None if sector == NO_SECTOR else "no sector ETF mapped"),
                         "mismatch": bool(e and e["tier"] and e["tier"] != tier),
                         "etf_reads": e["reads"] if e else None,
                         "n": len(groups[sector]), "names": groups[sector]})
        boxes.append({"tier": tier, "label": BOX_LABEL[tier], "text": T.TIER_TEXT[tier],
                      "n": sum(s["n"] for s in secs), "sectors": secs})

    out_rows = [r for r in rows if r["tier"] is None]
    by_reason = {k: sum(1 for r in out_rows if r["reason"] == k) for k in REASONS}
    placed = len(rows) - len(out_rows)
    cov = {"listed": len(rows), "placed": placed, "not_placed": len(out_rows),
           "lead": boxes[0]["n"], "mediocre": boxes[1]["n"], "lag": boxes[2]["n"],
           "by_reason": by_reason, "boundary": sum(1 for r in rows if r["boundary"]),
           "no_sector": sum(1 for r in rows if not r["sector"]),
           "split_list_read": splits_read,
           "split_on_file": sum(1 for r in rows if r["symbol"] in sp),
           "prior_stored": sum(1 for r in rows if r["prior_tier"]),
           "sector_etfs": len(etfs), "sector_etfs_placed": sum(1 for e in etfs.values() if e["tier"])}
    cov["text"] = (f"{placed} of {len(rows)} names placed · {len(out_rows)} not placed · "
                   f"closed bars as of {expected.isoformat()} · "
                   + ("split list read" if splits_read else "split list not read"))
    return {"state": "ok", "title": TITLE, "as_of": expected.isoformat(), "rule_text": rule_text(),
            "timing_note": TIMING_NOTE, "order_note": ORDER_NOTE, "focus_n": int(LC.LUK_TIER_BOX_FOCUS_N),
            "source": source, "roster": dict(ROSTER_NOTE), "coverage": cov, "boxes": boxes,
            "not_placed": out_rows,
            "sector_etfs": [dict(e, sector=s) for s, e in etfs.items()], "fault_text": None}


def unavailable(text: str) -> dict:
    out = dict.fromkeys(PAYLOAD_KEYS)
    out.update(state="unavailable", title=TITLE, rule_text=rule_text(), timing_note=TIMING_NOTE,
               order_note=ORDER_NOTE, focus_n=int(LC.LUK_TIER_BOX_FOCUS_N), roster=dict(ROSTER_NOTE),
               boxes=[], not_placed=[], sector_etfs=[], fault_text=text)
    return out


# ── I/O (reads only) ───────────────────────────────────────────────────────────────────────────────────────────
def newest_screens(store) -> Optional[dict]:
    """The newest saved `luk_screens` doc (ids are ISO dates) — ONE find; None on no handle, no doc or a fault."""
    try:
        c = store.screens
        if c is None:
            return None
        for d in c.find({}).sort("_id", -1).limit(1):
            return d
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_boxes: screens read failed: %s", type(exc).__name__)
    return None


def prior_daily(store, symbols) -> list:
    """Stored `luk_daily` docs of the names (date, symbol, facts.tier, facts.as_of) — ONE find; [] on a fault."""
    try:
        from chart_maps.gajjala import store as GS
        c = store.coll(GS.DAILY)
        if c is None:
            return []
        return list(c.find({"symbol": {"$in": sorted(symbols)}},
                           {"_id": 0, "date": 1, "symbol": 1, "facts.tier": 1, "facts.as_of": 1}))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_boxes: luk_daily read failed: %s", type(exc).__name__)
        return []


def build(now: Optional[datetime] = None, *, store=None, frames_fn=None, companies_fn=None, splits_fn=None) -> dict:
    """The served payload. Reads only: the newest saved screens, the saved daily bars of its names and their sector
    ETFs, company labels, splits on file, stored `luk_daily` tiers. OFF → {"state": "off"} and nothing is read."""
    if not LC.LUK_TIER_BOXES_ON:
        return dict(OFF)
    now = now or datetime.now(ET)
    if store is None:
        from chart_maps.luk import store as LS
        store = LS.default()
    doc = newest_screens(store)
    names = names_of(doc)
    if not names:
        return unavailable("No saved Luk list to read. Nothing is placed.")
    syms = [s for s, _ in names]
    from rotation.tracker import SECTOR_ETF
    from sepa.universe import theme_for
    try:
        if companies_fn is None:
            from companies.store import get_many_cached as companies_fn
        comp = companies_fn(syms) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_boxes: company labels failed: %s", type(exc).__name__)
        comp = {}
    etfs = sorted({SECTOR_ETF[str(c.get("sector"))] for c in comp.values()
                   if isinstance(c, dict) and str(c.get("sector")) in SECTOR_ETF})
    want = sorted(set(syms) | set(etfs))
    try:
        if frames_fn is None:
            from sepa.short_term.bars import load as frames_fn
        frames = frames_fn(want) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_boxes: saved bars unavailable: %s", type(exc).__name__)
        return unavailable("Saved daily bars could not be read. Nothing is placed.")
    try:
        if splits_fn is None:
            from sepa.short_term.build import load_splits as splits_fn
        splits = splits_fn(want)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_boxes: splits not read: %s", type(exc).__name__)
        splits = None
    day = str(doc.get("date") or doc.get("_id") or "")[:10]
    counts = {k: len(doc.get(k) or []) for k in LISTS}
    source = {"key": SOURCE_KEY, "date": day or None, "lists": counts,
              "text": "Saved Luk lists of " + (day or "an unknown day") + ": "
                      + ", ".join(f"{LIST_LABEL[k]} {counts[k]}" for k in LISTS)
                      + f" (top {int(LC.LUK_SCREEN_TOP_N)} each)"}
    return assemble(names, frames, expected_session(now), companies=comp, splits=splits,
                    prior_docs=prior_daily(store, syms), source=source, sector_etf=SECTOR_ETF, theme_fn=theme_for)
