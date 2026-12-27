"""🔭 Analyst Targets — the tab's list and the chip map (spec analyst-targets rev 4, §3.3-§3.5; 2026-12-27).

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a
tab for me in chart maps like Gajjala". Then: "MAKE SURE they have bonde sales check mark" / "Add a bonde score as a
column".

🔴 Outside Gajjala. Research / watch only, not measured. Display only: no gate, rank, alert, push, lane or order reads
this, and nothing here writes. The one outbound call is Massive's whole-market price snapshot, for the tab only, at most
once per QUOTE_TTL_SEC, failed calls included. `QUOTES_LIVE = False` serves stored closes and changes nothing else.

Order of the steps, and it matters:
  held-out names leave (split on record, price scale) → band → section → rating filter → sales filter → sort → row cap →
  FUD status, for its own readers only.
The sales filter runs before the cap, so a pass is never cut to make room for a fail. The band, rating and section counts
are taken before the sales filter.

Two memos, both for every user: the Mongo build and the finished quotes. FUD is never in either: it is read per request,
only when `fud_reader`, and added to NEW rows. Each quote is stamped once, when the snapshot returns, and keeps that time
for as long as it is served.
"""
from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timezone
from typing import Any, List, Optional
from zoneinfo import ZoneInfo

from chart_maps import live_card
from sepa import analyst_targets as T
from sepa import prices, quote_phase

from . import fud as FUD
from . import read as R
from . import sales as SALES

log = logging.getLogger("analyst_targets.tab")

ET = ZoneInfo("America/New_York")

TAB_KEY = "analyst_targets"
TAB_LABEL = "🔭 Analyst Targets"                       # HIS CALL (provisional) — §7 #12
API_PATH = "/chart-maps/analyst-targets"
MAP_PATH = API_PATH + "/map"
MAP_MAX_SYMBOLS = 200
ROWS_MAX = 250                                        # HIS CALL (provisional) — §7 #16
NAMED_MAX = 40
BASE_TTL_SEC = 900
QUOTE_TTL_SEC = 60                                    # HIS CALL (provisional) — §7 #16
QUOTES_LIVE = True
QUOTE_SOURCE = "Massive"

HEADLINE = "🔴 Outside Gajjala — a watch list, not a signal. Not measured."
HONESTY = ("Analyst targets are opinions with unknown dates. Nothing here shows that price moves to a target. Research and "
           "watch only.")
SORTS = (("discount", "Discount to target"), ("action_date", "Latest single-firm action"),
         ("eps_count", "EPS-estimate count"), ("revision", "Single-firm raises minus cuts"),
         ("sales_score", "Sales Confidence"))
DEFAULT_SORT = "discount"                             # HIS CALL (provisional) — §7 #3
DIRS = ("desc", "asc")                                # the first one is every sort's start (§7 #11: most raises first)
ANY_RATING, HIGH_RATING = "Any rating", "High rating"
RATINGS = (("all", ANY_RATING), ("high", HIGH_RATING + ": " + " or ".join(T.HIGH_RATING_LABELS)))
RATING_SCOPE = {"all": "", "high": HIGH_RATING.lower()}  # how the sales line names the rating filter it was counted after
DEFAULT_RATING = "all"                                # HIS CALL (provisional) — §7 #3
SECTION_ORDER = {key: i for i, (key, _) in enumerate(T.SECTIONS)}
RESEARCH_ONLY = "split_unverified"
EMPTY_TEXT = {
    "both_dates": "No name in this view has a checked split basis and both dates inside the cutoffs.",
    "action_old": "No name in this view.", "copy_old": "No name in this view.", RESEARCH_ONLY: "No name in this view."}

BAD_QUERY_TEXT = "symbols must be a comma-separated list of tickers"
BUILD_FAILED_TEXT = "The stored analyst data could not be read."

ROW_KEYS = ("symbol", "name", "section", "band", "price", "target", "math", "rating", "actions", "basis", "context", "flags",
            "sales")
CHIP_KEYS = ("text", "title")                         # what the tab reads; the board badge is the map route's
SALES_UNSERVED = ("text", "cite")                     # the text repeats the row's own fields; the source is said once, in `lines`
PRICE_KEYS = ("value", "source", "as_of", "as_of_kind", "text")
PHASE_WORDS = {"premarket": "pre-market", "regular": "regular session", "afterhours": "after hours",
               "overnight": "overnight session", "closed": "market closed"}


def _clock() -> datetime:
    return datetime.now(timezone.utc)


def _et(d: datetime) -> str:
    return d.astimezone(ET).isoformat(timespec="seconds")


def _n(n: int, one: str) -> str:
    return "%d %s%s" % (n, one, "" if n == 1 else "s")


# ───────────────────────────────────────────── the quotes: one whole-market call, stamped once
_QUOTE_LOCK = threading.Lock()
_QUOTES: dict = {"good": None, "failed_at": None}


def _quote_price(q: dict, read_at: datetime) -> dict:
    """One finished `quote_phase.from_massive` answer as a price. A trade keeps its own time; a day bar only has the time
    we read it, and says so."""
    v, ext = q["last_price"], q.get("_ext_ts")
    if ext is not None:
        when = datetime.fromtimestamp(ext, ET)
        kind, tail, day = "print", "last trade %s ET" % when.strftime("%m-%d %H:%M"), when.date().isoformat()
    else:
        kind, tail, day = "read", "read %s ET" % read_at.astimezone(ET).strftime("%H:%M"), None
    return {"raw": v, "value": T.round_price(v), "source": QUOTE_SOURCE, "as_of": q["as_of"], "as_of_kind": kind,
            "trade_day": day, "text": "%s, %s" % (T.price_text(v), tail)}


def _read_quotes(symbols, clock) -> Optional[dict]:
    """The ONE snapshot call, finished: {read_at, phase, prices}. None when it failed or came back empty."""
    try:
        rows, _ = prices.market_snapshot_with_meta()
        read_at = clock()
        ph = quote_phase.phase(read_at)
        bars = prices.bulk_live_prices(list(symbols), snaps={s: rows[s] for s in symbols if s in rows})
        out = {}
        for s, bar in bars.items():
            q = quote_phase.from_massive(s, bar, ph, now=read_at)
            if quote_phase.servable(q):
                out[s] = _quote_price(q, read_at)
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a URL can carry the key
        log.warning("analyst targets: quotes read failed: %s", type(exc).__name__)
        return None
    return {"read_at": read_at, "phase": ph, "prices": out} if out else None


def _age(then: Optional[datetime], now: datetime) -> float:
    return (now - then).total_seconds() if then is not None else float("inf")


def quotes(symbols, clock) -> Optional[dict]:
    """The finished quotes, or None (the tab then serves stored closes). Never queues: a caller who finds a read running,
    or a failed one less than QUOTE_TTL_SEC old, takes the previous quotes while they are younger than BASE_TTL_SEC."""
    if not QUOTES_LIVE:
        return None
    now = clock()
    good = _QUOTES["good"]

    def fallback() -> Optional[dict]:
        g = _QUOTES["good"]
        return g if g is not None and _age(g["read_at"], now) < BASE_TTL_SEC else None

    def fresh(g: Optional[dict]) -> bool:
        if g is None:
            return False
        both_closed = g["phase"] == "closed" and quote_phase.phase(now) == "closed"
        return _age(g["read_at"], now) < (BASE_TTL_SEC if both_closed else QUOTE_TTL_SEC)

    if fresh(good):
        return good
    if _age(_QUOTES["failed_at"], now) < QUOTE_TTL_SEC or not _QUOTE_LOCK.acquire(blocking=False):
        return fallback()
    try:
        if fresh(_QUOTES["good"]):                              # the read we just missed
            return _QUOTES["good"]
        if _age(_QUOTES["failed_at"], now) < QUOTE_TTL_SEC:
            return fallback()
        got = _read_quotes(symbols, clock)
        if got is None:
            _QUOTES["failed_at"] = clock()
            return fallback()
        _QUOTES.update(good=got, failed_at=None)
        return got
    finally:
        _QUOTE_LOCK.release()


# ───────────────────────────────────────────── the Mongo build
_BASE_LOCK = threading.Lock()
_BASE: dict = {"good": None, "failed_at": None}


def _build(now: datetime) -> dict:
    blocks = R.blocks_for(None, now=now, with_context=True)
    session = R.last_session(now)
    days = [b["actions"]["latest_single_firm_day"] for b in blocks.values() if b["actions"]["latest_single_firm_day"]]
    return {"built_at": now, "blocks": blocks, "session": session.isoformat() if session else None,
            "feed_through": max(days, default=None)}


def base(clock) -> tuple:
    """(build | None, stale_build). A failed build is not tried again for QUOTE_TTL_SEC and serves the previous one,
    marked stale until a build works again. While one caller builds, the others take the previous build; only a cold start
    waits."""
    now = clock()

    def previous(good: Optional[dict]) -> tuple:
        return good, good is not None and _BASE["failed_at"] is not None

    good = _BASE["good"]
    if good is not None and _age(good["built_at"], now) < BASE_TTL_SEC:
        return good, False
    if _age(_BASE["failed_at"], now) < QUOTE_TTL_SEC:
        return previous(good)
    if not _BASE_LOCK.acquire(blocking=good is None):
        return previous(good)
    try:
        good = _BASE["good"]                                    # a cold caller that waited finds the other's answer here
        if good is not None and _age(good["built_at"], now) < BASE_TTL_SEC:
            return good, False
        if _age(_BASE["failed_at"], now) < QUOTE_TTL_SEC:
            return previous(good)
        try:
            built = _build(now)
        except Exception as exc:                                # noqa: BLE001
            log.warning("analyst targets: build failed: %s", type(exc).__name__)
            _BASE["failed_at"] = clock()
            return previous(good)
        _BASE.update(good=built, failed_at=None)
        return built, False
    finally:
        _BASE_LOCK.release()


def _reset_memos() -> None:
    """Tests only."""
    _QUOTES.update(good=None, failed_at=None)
    _BASE.update(good=None, failed_at=None)


# ───────────────────────────────────────────── every name at one price
def _recent(quotes_: dict, session: Optional[str]) -> dict:
    """The quotes without a last trade older than the stored-close age limit: that name is priced as if it had no quote."""
    oldest = R.oldest_price_day(date.fromisoformat(session) if session else None)
    return {s: p for s, p in quotes_.items() if p["trade_day"] is None or (oldest is not None and p["trade_day"] >= oldest)}


def _entry(facts: dict, live: Optional[dict]) -> dict:
    """Live quote, else the stored close, else unpriced. A live price too far from our last stored close leaves the bands."""
    close = facts["close"]
    price = live or R.close_price(close)
    b = facts["basis"]
    if live and b is not None and not T.held_out(b) and T.live_jump(live["raw"], close["value"], max_jump=R.JUMP_RATIO):
        b = {"state": "scale_unverified", "reason": "price_jump_live", "split": None,
             "record_read_day": b["record_read_day"], "text": T.live_jump_text(live["raw"], close["value"], close["day"])}
    return R.priced(facts, price, basis=b)


def _group(entries: List[dict], *states: str) -> List[dict]:
    return sorted((e for e in entries if e["state"] in states), key=lambda e: e["symbol"])


def _checked(entries: List[dict]) -> List[dict]:
    return [e for e in entries if e["section"] != RESEARCH_ONLY]


def _research_only(entries: List[dict]) -> List[dict]:
    return [e for e in entries if e["section"] == RESEARCH_ONLY]


def _sales(entries: List[dict]) -> List[dict]:
    return [e["sales"] for e in entries]


# ───────────────────────────────────────────── order
def _sort_value(e: dict, sort: str) -> Optional[float]:
    if sort == "action_date":
        day = e["actions"]["latest_single_firm_day"]
        return date.fromisoformat(day).toordinal() if day else None
    if sort == "eps_count":
        return e["target"]["coverage"]["eps_n"]
    if sort == "revision":
        return e["actions"]["net"]
    if sort == "sales_score":
        return e["sales"]["score"]
    return e["raw_math"]["discount_pct"]


def ordered(entries: List[dict], sort: str, direction: str) -> List[dict]:
    """Section, then the sort value (unknown last in BOTH directions; 0 is a value), then the biggest discount, then the
    symbol."""
    sign = 1 if direction == "asc" else -1

    def key(e: dict):
        v = _sort_value(e, sort)
        return (SECTION_ORDER[e["section"]], v is None, 0 if v is None else sign * v, -e["raw_math"]["discount_pct"],
                e["symbol"])
    return sorted(entries, key=key)


# ───────────────────────────────────────────── the served pieces
def _row(e: dict) -> dict:
    out = {k: e[k] for k in ROW_KEYS}
    out["price"] = {k: e["price"][k] for k in PRICE_KEYS}
    chip = T.chip(dict(e, price=out["price"]))
    out["chip"] = {k: chip[k] for k in CHIP_KEYS}
    out["sales"] = {k: v for k, v in e["sales"].items() if k not in SALES_UNSERVED}
    return out


def _held(e: dict) -> dict:
    out = {"symbol": e["symbol"], "name": e["name"], "reason": e["basis"]["reason"], "text": e["basis"]["text"],
           "mean": e["target"]["mean"], "fetched_day": e["target"]["fetched_day"],
           "latest_single_firm_day": e["actions"]["latest_single_firm_day"],
           "latest_single_firm": e["actions"]["latest_single_firm"]}
    if e["state"] == "quarantined":
        out["split"] = e["basis"]["split"]
    return out


def _failed_text(e: dict) -> str:
    return "our target copy failed on %s" % T._md(e["target"]["fetched_day"])


def _unpriced_text(e: dict) -> str:
    c = e["close"]
    if c["state"] == "none":
        return "no stored close and no live quote"
    return "no live quote, and the last stored close is old (%s)" % T._md(c["day"])


def _bands(banded: List[dict]) -> List[dict]:
    out = []
    for key, label, listed in T.BANDS:
        n = {s: 0 for s in SECTION_ORDER}
        for e in banded:
            if e["band"] == key:
                n[e["section"]] += 1
        out.append(dict({"key": key, "label": label, "listed": listed,
                         "count": sum(v for s, v in n.items() if s != RESEARCH_ONLY)}, **n))
    return out


def _rated(entries: List[dict], rating: str) -> List[dict]:
    return [e for e in entries if rating == "all" or T.rating_is_high(e["rating"])]


def _counts(entries: List[dict], banded: List[dict], bands: List[dict]) -> dict:
    target = [e for e in entries if e["state"] not in ("fetch_failed", "no_target", "no_copy", "no_data")]
    n = {k: 0 for k in ("copy_7d", "copy_90d", "copy_older", "firm_action_90d", "firm_action_older", "firm_action_none")}
    sales = {"sales_%s" % key: 0 for key, _ in SALES.STATES}
    for e in target:
        n[T.copy_age_key(e["target"]["fetched_age_days"])] += 1
        n[T.action_age_key(e["actions"]["latest_single_firm_age_days"])] += 1
        sales["sales_%s" % e["sales"]["state"]] += 1
    live = sum(1 for e in banded if e["price"]["source"] == QUOTE_SOURCE)
    cover = [e["target"]["coverage"] for e in target]
    thin = [c["thin"] for c in cover if c["thin"] is not None]
    held = _group(entries, "scale_unverified")
    return dict({
        "docs": len(entries), "with_target": len(target), "fetch_failed": len(_group(entries, "fetch_failed")),
        "no_target": len(entries) - len(target) - len(_group(entries, "fetch_failed")),
        "quarantined": len(_group(entries, "quarantined")), "scale_unverified": len(held),
        "price_jump_live": sum(1 for e in held if e["basis"]["reason"] == "price_jump_live"),
        "no_price": len(_group(entries, "no_price")),
        "split_ok": sum(b["count"] for b in bands), "split_unverified": sum(b[RESEARCH_ONLY] for b in bands),
        "priced_live": live, "priced_close": len(banded) - live,
        "rating_known": sum(1 for e in target if e["rating"]["state"] == "known"),
        "rating_high": sum(1 for e in target if T.rating_is_high(e["rating"])),
        "eps_count_on_file": sum(1 for c in cover if c["eps_n"] is not None),
        "coverage_unknown": sum(1 for c in cover if c["target_n"] is None),
        "thin": sum(thin) if thin else None}, **n, **sales)


def _count_line(band: dict) -> str:
    within = ("%d days" % T.COPY_OLD_DAYS if T.COPY_OLD_DAYS == T.ACTION_OLD_DAYS
              else "%d and %d days" % (T.COPY_OLD_DAYS, T.ACTION_OLD_DAYS))
    return ("%s: %s with a checked split basis · %d with our copy and the latest single-firm action within %s · "
            "%d research only, split unverified" % (ANY_RATING, _n(band["count"], "name"), band["both_dates"], within, band[RESEARCH_ONLY]))


def _quotes_block(q: Optional[dict], session: Optional[str], now: datetime) -> dict:
    if q is None:
        return {"state": "stored_close", "read_at": None, "phase": quote_phase.phase(now), "source": None,
                "text": "No live quotes: stored closes, last session %s" % T._md(session)}
    return {"state": "live", "read_at": _et(q["read_at"]), "phase": q["phase"], "source": QUOTE_SOURCE,
            "text": "%s quotes read %s ET, %s" % (QUOTE_SOURCE, q["read_at"].astimezone(ET).strftime("%m-%d %H:%M"),
                                                  PHASE_WORDS.get(q["phase"], q["phase"]))}


def thresholds() -> dict:
    return {
        "head_target": T.HEAD_TARGET, "at_band": list(T.AT_BAND), "below_band": list(T.BELOW_BAND),
        "copy_fresh_days": T.COPY_FRESH_DAYS, "copy_old_days": T.COPY_OLD_DAYS, "action_old_days": T.ACTION_OLD_DAYS,
        "thin_coverage_max": T.THIN_COVERAGE_MAX, "rating_old_days": T.RATING_OLD_DAYS,
        "high_rating_labels": list(T.HIGH_RATING_LABELS), "split_ignore_max": T.SPLIT_IGNORE_MAX,
        "unverified_listed": T.UNVERIFIED_LISTED, "jump_ratio": R.JUMP_RATIO,
        "close_max_sessions_behind": R.CLOSE_MAX_SESSIONS_BEHIND, "actions_window_days": R.ACTIONS_WINDOW_DAYS,
        "rows_max": ROWS_MAX, "quotes_live": QUOTES_LIVE, "quote_ttl_sec": QUOTE_TTL_SEC, "base_ttl_sec": BASE_TTL_SEC,
        "sales_stale_days": SALES.SALES_STALE_SEC // SALES.DAY_SEC, "quarter_old_days": SALES.QUARTER_OLD_DAYS,
        "sales_default_view": SALES.DEFAULT_VIEW}


def lines() -> dict:
    """The words of the fold. Every number comes from the constant that enforces it."""
    sales = SALES.rule_lines()
    jump, step = "%gx" % R.JUMP_RATIO, "%gx" % prices._SCALE_GLITCH_RATIO
    return {
        "honesty": HONESTY,
        "rules": [
            "Discount = 1 − price ÷ %s target. Midpoint = halfway from the price to that target." % T.HEAD_TARGET,
            "Main list: a checked split basis, our copy at most %d days old and the latest single-firm action at most %d days "
            "old." % (T.COPY_OLD_DAYS, T.ACTION_OLD_DAYS),
            "Held out of every band: a split on record after our copy or after the latest single-firm action. Splits of %.0f%% "
            "or less are ignored." % ((T.SPLIT_IGNORE_MAX - 1) * 100),
            "Held out as price scale unverified: Yahoo's price in the copy and our close that day differ by more than %s, our "
            "closes moved %s or more in one session since the copy, or the live price is more than %s away from our last "
            "stored close." % (jump, step, jump),
        ] + sales["rules"],
        "data": [
            "The badge on other boards uses the last stored close; this tab uses the live quote. On a big day the two can "
            "differ.",
            "The latest single-firm action is one firm's action. It does not date the consensus target.",
        ] + sales["data"],
        "sources": [
            "Targets and broker actions: %s, as we copied them." % T.TARGET_SOURCE,
            "Rating: %s." % T.RATING_SOURCE,
            "Prices: %s quotes, else our stored daily closes. Split records: our stored split file." % QUOTE_SOURCE,
            "Market cap, dollar volume and share count: stored copies, each with its own date.",
        ],
        "gaps": [
            "Whether stocks reach these targets has not been measured: the app keeps no history of the consensus target.",
            "For most names our split check is missing or older than the copy; those are listed apart as research only.",
            "No count of price-target analysts is on file, so target coverage is unknown for every name; the count shown is "
            "analysts with an EPS estimate.",
            "A price ratio can flag a scale problem; it cannot prove a split.",
            "The live price check does not see a split smaller than %s, such as 5-for-4." % jump,
            "Yahoo gives no target currency on file, so a foreign listing can show a false gap.",
        ] + sales["gaps"],
    }


# ───────────────────────────────────────────── the lookup
def _lookup(symbol: Optional[str], by_symbol: dict, view: str) -> Optional[dict]:
    if symbol is None:
        return None
    e = by_symbol.get(symbol)

    def out(state: str, text: str, band: Optional[str] = None, row: Optional[dict] = None) -> dict:
        return {"symbol": symbol, "state": state, "band": band, "row": row, "text": text}

    if e is None:
        return out("not_on_file", "%s: no analyst target copy on file." % T._first_upper(T.NO_COPY_WORDS))
    if e["state"] in ("ok", "unverified"):
        label, listed = {k: (lb, li) for k, lb, li in T.BANDS}[e["band"]]
        text = "%s. %s." % (label, dict(T.SECTIONS)[e["section"]])
        if not listed:
            text += " Counted, not listed."
        if not SALES.keep(e["sales"], view):
            text += " Hidden by the sales filter (Bonde sales check: %s)." % e["sales"]["state"]
        return out("row", text, e["band"], _row(e))
    if e["state"] in ("quarantined", "scale_unverified"):
        return out(e["state"].replace("quarantined", "quarantine"), e["basis"]["text"])
    if e["state"] == "no_price":
        return out("unpriced", T._first_upper(_unpriced_text(e)) + ".")
    if e["state"] == "fetch_failed":
        return out("fetch_failed", T._first_upper(_failed_text(e)) + ".")
    return out("no_target", "Our copy of %s holds no target." % T._md(e["target"]["fetched_day"]))


# ───────────────────────────────────────────── the tab
def _pick(value: Any, keys, default: str) -> str:
    return value if isinstance(value, str) and value in keys else default


def _params(band, sort, direction, rating, sales, symbol) -> dict:
    asked = live_card.normalize([symbol])
    return {"band": _pick(band, [k for k, _, listed in T.BANDS if listed], T.DEFAULT_BAND),
            "sort": _pick(sort, dict(SORTS), DEFAULT_SORT), "dir": _pick(direction, DIRS, DIRS[0]),
            "rating": _pick(rating, dict(RATINGS), DEFAULT_RATING), "sales": SALES.view_of(sales),
            "symbol": asked[0] if asked else None}


def _shell(params: dict, now: datetime) -> dict:
    """Every key of the payload, empty: the error answer, and the frame of the ready one."""
    return {
        "status": "error", "reason": BUILD_FAILED_TEXT, "tab": TAB_KEY, "label": TAB_LABEL, "display_only": True,
        "headline": HEADLINE, "count_line": None, "generated_at": _et(now), "base_built_at": None, "stale_build": False,
        "session_close": None, "action_feed_through": None,
        "quotes": {"state": "stored_close", "read_at": None, "phase": quote_phase.phase(now), "source": None, "text": None},
        "params": params, "thresholds": thresholds(), "bands": [], "sorts": [{"key": k, "label": lb} for k, lb in SORTS],
        "ratings": [], "sections": [], "sales_views": [], "sales_line": None, "counts": {}, "rows": [], "rows_max": ROWS_MAX,
        "truncated": 0, "quarantine": [], "quarantine_more": 0, "scale_unverified": [], "scale_unverified_more": 0,
        "failed": [], "failed_more": 0, "unpriced": [], "unpriced_more": 0, "lookup": None, "lines": lines()}


def _view(build: dict, q: Optional[dict], params: dict, now: datetime) -> dict:
    live = _recent(q["prices"], build["session"]) if q else {}
    entries = [_entry(f, live.get(s)) for s, f in build["blocks"].items()]
    banded = [e for e in entries if e["band"] is not None]
    bands = _bands(banded)
    band = next(b for b in bands if b["key"] == params["band"])

    in_band = [e for e in banded if e["band"] == params["band"]]
    before = _rated(in_band, params["rating"])
    kept = [e for e in before if SALES.keep(e["sales"], params["sales"])]
    shown = ordered(kept, params["sort"], params["dir"])[:ROWS_MAX]
    views = SALES.view_counts(_sales(_checked(before)), _sales(_research_only(before)))

    sections = []
    for key, label in T.SECTIONS:
        mine = [e for e in before if e["section"] == key]
        n = sum(1 for e in kept if e["section"] == key)
        hidden = SALES.hidden_counts(_sales(mine), params["sales"])
        empty = None if n else SALES.empty_text(len(mine), hidden, params["sales"]) or EMPTY_TEXT[key]
        sections.append({"key": key, "label": label, "count": n, "shown": sum(1 for e in shown if e["section"] == key),
                         "before_sales": len(mine), "hidden": hidden, "empty": empty})

    out = {
        "status": "ready", "reason": None, "count_line": _count_line(band), "base_built_at": _et(build["built_at"]),
        "session_close": build["session"], "action_feed_through": build["feed_through"],
        "quotes": _quotes_block(q, build["session"], now), "bands": bands,
        "ratings": [{"key": k, "label": lb, "count": len(_checked(_rated(in_band, k))),
                     "split_unverified": len(_research_only(_rated(in_band, k)))} for k, lb in RATINGS],
        "sections": sections, "sales_views": views, "sales_line": SALES.line(views, params["sales"], RATING_SCOPE[params["rating"]]),
        "counts": _counts(entries, banded, bands), "rows": [_row(e) for e in shown], "truncated": len(kept) - len(shown),
        "lookup": _lookup(params["symbol"], {e["symbol"]: e for e in entries}, params["sales"])}
    for name, state, serve in (
            ("quarantine", "quarantined", _held), ("scale_unverified", "scale_unverified", _held),
            ("failed", "fetch_failed", lambda e: {"symbol": e["symbol"], "text": _failed_text(e)}),
            ("unpriced", "no_price", lambda e: {"symbol": e["symbol"], "text": _unpriced_text(e)})):
        group = _group(entries, state)
        out[name] = [serve(e) for e in group[:NAMED_MAX]]
        out[name + "_more"] = max(0, len(group) - NAMED_MAX)
    return out


def _add_fud(out: dict) -> None:
    """The FUD readers' own fields, on NEW rows of this one answer. Never called for anyone else."""
    look = out["lookup"]
    found = look["row"] if look else None
    read = FUD.read_reports(R.handle(), [r["symbol"] for r in out["rows"]] + ([found["symbol"]] if found else []))
    out["fud"] = FUD.head(read)
    out["rows"] = FUD.attach(out["rows"], read)
    if found:
        out["lookup"] = dict(look, row=FUD.attach([found], read)[0])


def served(*, band=None, sort=None, direction=None, rating=None, sales=None, symbol=None, fud_reader: bool = False,
           now: Optional[datetime] = None) -> dict:
    """The tab's answer. Never raises; an unknown parameter = the default. `now` = a fixed clock (tests)."""
    clock = (lambda: now) if now is not None else _clock
    params = _params(band, sort, direction, rating, sales, symbol)
    out = _shell(params, clock())
    try:
        build, stale = base(clock)
        if build is None:
            return out
        q = quotes([s for s, f in build["blocks"].items() if f["basis"] is not None], clock)
        ready = _view(build, q, params, clock())
        if fud_reader is True:
            _add_fud(ready)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("analyst targets: answer failed: %s", type(exc).__name__)
        return out
    out.update(ready, stale_build=stale)
    return out


# ───────────────────────────────────────────── the chip map
def parse(symbols: Any) -> List[str]:
    return live_card.normalize(symbols.split(",")) if isinstance(symbols, str) else []


def too_many_text(n: int) -> str:
    return "up to %d symbols per read — %d sent" % (MAP_MAX_SYMBOLS, n)


def _badge(facts: dict) -> dict:
    e = R.priced(facts, R.close_price(facts["close"]))
    c = T.chip(e)
    return {"state": c["state"], "tone": c["tone"], "text": c["text"], "compact": c["compact"], "title": c["title"],
            "band": e["band"] if e["state"] == "ok" else None, "discount_pct": e["math"]["discount_pct"] if e["math"] else None,
            "as_of": {"price": e["price"]["as_of"] if e["price"] else None, "copy": e["target"]["fetched_day"],
                      "single_firm_action": e["actions"]["latest_single_firm_day"], "rating": e["rating"]["period"]}}


def map_payload(symbols: List[str], *, now: Optional[datetime] = None) -> dict:
    """The chip of every asked symbol (`no_data` when nothing is on file), on the last stored close. Four finds, no
    network. Raises `R.StoreDown` when a store cannot be read, so "no analyst data" is never claimed on a fault."""
    blocks = R.blocks_for(symbols, now=now or _clock())
    return {"items": {s: _badge(blocks[s]) for s in symbols}, "n": len(symbols), "max_symbols": MAP_MAX_SYMBOLS,
            "price_basis": "stored_close"}
