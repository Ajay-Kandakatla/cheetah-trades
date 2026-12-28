"""🔬 Research Watch List: the tab's answer (build spec 2026-12-28 §3.4, §3.5).

Dot, for Ajay, 2026-12-28: a "persistent owner-scoped cumulative research roster ... Pins survive daily ranking or filter changes
until explicitly archived".

🔴 Outside Gajjala. Research / watch only, not measured. Display only: no gate, rank, alert or order reads this, and nothing here
writes. The roster is `store.read()`. Everything beside a pin is read at request time through the #42 engine (`analyst_targets`),
at the last stored close: no live quote, no provider, no memo, so an add shows at once. The daily chart on a card is another read,
the app's shared chart service: it can call the provider and end with today's live bar, and the fold says so.

Easy to get wrong, pinned by the tests:
  - The roster alone decides which names are listed, and in which place. "Now", a missing price, a name that left the scan: each
    changes the words beside a pin, never the list.
  - A roster or a market store that cannot be read is an error, with every count null. It is never an empty list.
  - Counts are taken over the whole roster; a page cuts the list, never a count. A pin whose group document is missing keeps its
    place under the group's key.
  - The news claims are read only when `fud_reader`, for the names of the page and the lookup, and sit in `facts`.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional

from analyst_targets import fud as FUD
from analyst_targets import overlap as OVERLAP
from analyst_targets import read as R
from analyst_targets import risk as RISK
from analyst_targets import sales as SALES
from analyst_targets import tab as AT
from sepa import analyst_targets as T

from . import qualify as Q
from . import read as READ
from . import seed, store

log = logging.getLogger("research_watch.tab")

TAB_KEY = "research_watch"
TAB_LABEL = "🔬 Research Watch List"                  # HIS CALL §7 #13
API_PATH = "/chart-maps/research-watch"
EDIT_PATH = API_PATH + "/edit"

ACTIVE, ARCHIVED = "active", "archived"
STATUSES = (ACTIVE, ARCHIVED)
ON_FILE, NOT_ON_FILE = "on_file", "not_on_file"

HEADLINE = AT.HEADLINE
HONESTY = ("A list of names to look at again, kept until you archive them. Being on it says nothing about what a price will do. "
           "A missing value is unknown, never a pass.")
ERROR_TEXT = "The stored list or the data beside it could not be read. This does not mean that the list is empty."
EMPTY_TEXT = "Nothing is pinned yet."
READ_ONLY_TEXT, WRITES_TEXT = "Read only for now", "Only you can add, edit or archive"
NOT_IN_SCAN_TEXT = "not in the latest SEPA scan; that is not a failed screen"
NOT_REVIEWED_TEXT = "not reviewed yet"
SHARED_GAPS = ("Yahoo does not say which firms", "No count of price-target analysts", "Yahoo gives no target currency")      # of `AT.lines()`


# ───────────────────────────────────────────── small helpers
def _iso_day(v: Any) -> Optional[str]:
    """The ET day of a stored instant. Mongo's times carry no zone and are UTC."""
    return R._iso(R._et_day(T._instant(v)))


def _symbols(pins: Iterable[dict]) -> List[str]:
    return list(dict.fromkeys(p["symbol"] for p in pins))


def groups_of(roster: dict) -> List[dict]:
    """Every group in its order, then one for each pin whose group document is missing: no pin is ever left out."""
    known = sorted(roster["groups"], key=lambda g: (g.get("order") is None, g.get("order") or 0, str(g["_id"])))
    out = [{"key": g["_id"], "label": g.get("label") or g["_id"], "kind": g.get("kind"), "note": g.get("note")} for g in known]
    lost = sorted({p["group"] for p in roster["pins"]} - {g["key"] for g in out})
    return out + [{"key": key, "label": key, "kind": None, "note": None} for key in lost]


def pins_in(roster: dict, groups: List[dict], status: str) -> dict:
    """{group key: its pins of this status}, in the store's own order. No market figure is in that order."""
    out: dict = {g["key"]: [] for g in groups}
    for p in sorted(roster["pins"], key=store.pin_order):
        if p["status"] == status:
            out[p["group"]].append(p)
    return out


# ───────────────────────────────────────────── what stands beside a name
def _listing(symbol: str, facts: dict, company: Any, notes: Iterable[Optional[str]]) -> dict:
    exchange = T._text(Q._dict(company).get("exchange"))
    if facts["close"]["day"]:
        text = "On file, exchange code %s" % exchange if exchange else "On file, exchange not on file"
        return {"state": ON_FILE, "exchange": exchange, "text": text}
    if exchange or facts["name"] or facts["on_file"]:           # something is stored, so "nothing is known" would be untrue
        text = "No price bars of %s are in our stores, so most values are unknown here." % symbol
    else:
        text = "%s is not a ticker in our stores. Nothing is known about it here." % symbol
    note = next((n for n in notes if n), None)
    return {"state": NOT_ON_FILE, "exchange": exchange, "text": "%s %s" % (text, note) if note else text}


def _chart(row: Optional[dict], scan_day: Optional[str]) -> dict:
    out = {"stage": None, "rs_rank": None, "day": scan_day, "text": NOT_IN_SCAN_TEXT if scan_day else Q.NO_SCAN_TEXT}
    if row is None or scan_day is None:
        return out
    stage, rank, label = T._num(row.get("stage")), T._num(row.get("rs_rank")), T._text(row.get("stage_label"))
    stage, rank = (int(v) if v is not None else None for v in (stage, rank))
    words = "Stage %d" % stage if stage is not None else "stage %s" % label if label else "stage not on file"
    return dict(out, stage=stage, rs_rank=rank, text="%s, %s, scan of %s" % (
        words, "RS rank %d" % rank if rank is not None else "RS rank not on file", scan_day))


def look(roster: dict, symbols: Iterable[str], *, db, now: datetime) -> dict:
    """{"rows": {SYM: {"facts", "now", "strict", "chart", "listing"}}, "scan_at"}: `scan_at` = the stamp of the scan used, None
    without one. Ten finds and one count, whatever the number of names. Raises `R.StoreDown`."""
    syms = list(dict.fromkeys(symbols))
    if not syms:
        return {"rows": {}, "scan_at": None}
    today, limits = now.astimezone(R.ET).date(), OVERLAP.limits({})["values"]
    scan = READ.scan_of(db, syms, now=now)
    records, companies = READ.etf_records(db, syms), READ.companies(db, syms)
    blocks = R.blocks_for(syms, now=now, db=db, with_context=True, scan=scan)
    in_scan, scan_day = {r["symbol"]: r for r in scan.get("all_results", ())}, _iso_day(scan.get("generated_at"))
    notes: dict = {}
    for p in sorted(roster["pins"], key=lambda p: p["status"] != ACTIVE):
        notes.setdefault(p["symbol"], []).append(p.get("listing_note"))
    rows = {}
    for sym in syms:
        company = companies.get(sym)
        entry = AT._entry(blocks[sym], None)
        entry["name"] = entry["name"] or T._text(Q._dict(company).get("name"))
        etf, judged = Q.etf_class(records.get(sym), company, today=today), OVERLAP.judge(entry, limits, today)
        strict, shown = Q.strict_of(judged, etf)
        rows[sym] = {"facts": AT._row(dict(entry, overlap=shown) if shown else entry),
                     "now": Q.now_block(dict(entry, overlap=judged), etf, scan_day, today=today), "strict": strict,
                     "chart": _chart(in_scan.get(sym), scan_day), "listing": _listing(sym, entry, company, notes.get(sym, ()))}
    return {"rows": rows, "scan_at": scan.get("generated_at")}


def rows_for(roster: dict, symbols: Iterable[str], *, db, now: datetime) -> dict:
    """{SYM: {"facts", "now", "strict", "chart", "listing"}}, the same for the tab and for Dot's reader."""
    return look(roster, symbols, db=db, now=now)["rows"]


# ───────────────────────────────────────────── one pin
def flags_of(pin: dict) -> List[dict]:
    return [{"key": f, "text": seed.FLAGS[f]} for f in pin.get("flags") or [] if f in seed.FLAGS]


def origin_text(pin: dict) -> Optional[str]:
    """Where the pin came from, with the words of that day. Never mixed with "now"."""
    origin = pin.get("origin")
    if not origin:
        return None
    return " · ".join(["From the scan of %s" % (_iso_day(origin.get("scan_at")) or "a day that is not on file")]
                      + [f["text"] for f in flags_of(pin)])


def latest_review(pins: Iterable[dict]) -> Optional[dict]:
    """The newest review among a name's pins: {"day", "note"}."""
    found = [p["review"] for p in pins if isinstance(p.get("review"), dict) and T._instant(p["review"].get("at")) is not None]
    if not found:
        return None
    r = max(found, key=lambda r: T._instant(r["at"]))
    return {"day": _iso_day(r["at"]), "note": r.get("note")}


def _pin(pin: dict, seen: dict, mine: List[dict], labels: dict) -> dict:
    """One served row. `mine` = every pin of this name; `labels` = {group key: label}, in the groups' order."""
    review = latest_review(mine)
    homes = {p["group"] for p in mine if p["status"] == ACTIVE}
    return {
        "symbol": pin["symbol"], "name": seen["facts"]["name"], "group": pin["group"],
        "groups": [{"key": k, "label": lb} for k, lb in labels.items() if k in homes],
        "pin": {"status": pin["status"], "reason": pin.get("reason"), "asked": pin.get("asked"), "listing_note": pin.get("listing_note"),
                "flags": flags_of(pin), "origin_text": origin_text(pin), "added_day": _iso_day(pin.get("added_at")),
                "archived_day": _iso_day(pin.get("archived_at")), "archive_note": pin.get("archive_note"), "review": review,
                "review_text": "reviewed %s" % (review["day"] or "on an unknown day") if review else NOT_REVIEWED_TEXT},
        **{k: seen[k] for k in ("listing", "now", "strict", "chart", "facts")}}


# ───────────────────────────────────────────── the counts and the words
def _names(n: int, one: str) -> str:
    return "%s %s%s" % ("{:,}".format(n), one, "" if n == 1 else "s")


def _group(g: dict, active: List[dict], archived: List[dict], rows: dict) -> dict:
    """One heading: its "now" counts are over every active pin of the group, whatever page is open."""
    n = {state: 0 for state in Q.STATES}
    weak = 0
    for p in active:
        now = rows[p["symbol"]]["now"]
        n[now["state"]] += 1
        weak += now["weak_base"] is True
    line = "no active pin"
    if active:
        line = "%s · %d %s the cohort rules now · %d cannot tell · %d not qualified" % (
            _names(len(active), "pin"), n[Q.MET], "meets" if n[Q.MET] == 1 else "meet", n[Q.UNKNOWN], n[Q.FAIL])
        line += " · %d on a weak revenue base" % weak if weak else ""
    return dict(g, active=len(active), archived=len(archived), now=dict(n, weak_base=weak), line=line)


def _counts(roster: dict, groups: List[dict], rows: dict) -> dict:
    active = [p for p in roster["pins"] if p["status"] == ACTIVE]
    names, archived = _symbols(active), len(roster["pins"]) - len(active)
    lost = sum(1 for s in names if rows[s]["listing"]["state"] == NOT_ON_FILE)
    line = "%s · %s · %s · %d archived" % (_names(len(active), "pin"), _names(len(names), "name"), _names(len(groups), "group"), archived)
    line += " · %d without price bars in our stores" % lost if lost else ""
    return {"pins": len(active), "names": len(names), "groups": len(groups), "archived": archived, "not_on_file": lost,
            "line": line if roster["pins"] else EMPTY_TEXT}


def _but(texts: List[str], start: str) -> List[str]:
    return [s for s in texts if not s.startswith(start)]


def lines() -> dict:
    """The words of the fold. Every number comes from the constant that enforces it."""
    said, at = SALES.rule_lines(), AT.lines()
    strict = " · ".join("%s %s" % (r["label"], r["text"]) for r in OVERLAP.limit_rows(OVERLAP.limits({})["values"]))
    return {
        "honesty": HONESTY,
        "rules": [
            "A pin stays until you archive it. No scan, filter, price or label removes or moves one, and nothing is deleted.",
            "\"Now\" asks whether a name meets the cohort rules today: price under $%s, ADR of %g%% or more on both figures, the Bonde sales "
            "check passed, and not an ETF. It is a label: it filters, sorts and archives nothing." % (
                OVERLAP._plain(OVERLAP.PRICE_MAX), OVERLAP.ADR_MIN_PCT),
            "One known miss = not qualified. Nothing missed but something unknown = cannot tell. Unknown is never a pass.",
            "ETF class: a stored \"not an ETF\" counts only when that record has a day and the stored company record names a "
            "sector.",
            "The strict filter is the one of the %s overlap: %s. An ETF is not judged." % (AT.TAB_LABEL, strict),
        ] + _but(said["rules"], "The sales filter only"),
        "data": [
            "The list reads stored data only and calls no data provider: a price in words is the last stored close, with its own day.",
            "The daily chart on a card is the app's shared chart. Loading it can call the price provider once, and it can end with today's "
            "live bar, later than the close printed on the card.",
            "The scan is the newest one whose rows are all in the archive. A name outside it is not a failed screen, and its stored figures "
            "can be old.",
            "The words from the source scan describe that day. \"Now\" is worked out again on every read.",
        ] + said["data"],
        "sources": _but(at["sources"], "Prices:") + [
            "Prices: our stored daily closes; a card's chart can add today's live bar. Split records: our stored split file. Scan: our stored scan archive.",
            "ETF class and names: stored Yahoo records."],
        "gaps": [
            "Whether pinned names do better than others has not been measured.",
            "Some tickers are in none of our stores: every value of theirs is unknown, and no other ticker is shown in their place.",
        ] + [s for s in at["gaps"] if s.startswith(SHARED_GAPS)]}


# ───────────────────────────────────────────── the tab
def _shell(params: dict, now: datetime) -> dict:
    """Every key of the payload, unread: the error answer, and the frame of the ready one."""
    on = store.WRITES_ON is True
    return {
        "status": "error", "reason": ERROR_TEXT, "tab": TAB_KEY, "label": TAB_LABEL, "display_only": True, "headline": HEADLINE,
        "generated_at": AT._et(now), "session_close": None, "scan_at": None,
        "writes": {"on": on, "text": WRITES_TEXT if on else READ_ONLY_TEXT},
        "limits": {"symbols_max": store.SYMBOLS_MAX, "reason_max": store.REASON_MAX, "note_max": store.NOTE_MAX, "label_max": store.LABEL_MAX},
        "counts": {k: None for k in ("pins", "names", "groups", "archived", "not_on_file", "line")},
        "groups": [], "params": params, "list": None, "lookup": None, "risk_legend": RISK.legend(), "lines": lines()}


def _lookup(symbol: Optional[str], roster: dict, rows: dict, labels: dict) -> Optional[dict]:
    if symbol is None:
        return None
    order = list(labels)
    mine = sorted((p for p in roster["pins"] if p["symbol"] == symbol), key=lambda p: (p["status"] != ACTIVE, order.index(p["group"])))
    if not mine:
        return {"symbol": symbol, "state": "not_pinned", "text": "%s is not on this list." % symbol, "row": None}
    row = _pin(mine[0], rows[symbol], mine, labels)
    if mine[0]["status"] == ACTIVE:
        return {"symbol": symbol, "state": "pinned", "text": "%s is pinned in: %s." % (symbol, ", ".join(g["label"] for g in row["groups"])), "row": row}
    where = ", ".join(labels[p["group"]] for p in mine)
    return {"symbol": symbol, "state": ARCHIVED, "text": "%s is archived. It was pinned in: %s." % (symbol, where), "row": row}


def _view(roster: dict, params: dict, asked: Any, now: datetime, frame: dict, fud_reader: bool) -> dict:
    """`params` takes the group that is shown. `frame` = the shell this answer goes into, for its size."""
    groups = groups_of(roster)
    labels = {g["key"]: g["label"] for g in groups}
    active, archived = pins_in(roster, groups, ACTIVE), pins_in(roster, groups, ARCHIVED)
    keys = list(labels)
    params["group"] = AT._pick(params["group"], keys, keys[0] if keys else None)
    listed = (active if params["status"] == ACTIVE else archived).get(params["group"], [])
    of_name: dict = {}
    for p in roster["pins"]:
        of_name.setdefault(p["symbol"], []).append(p)
    want = _symbols([p for pins in active.values() for p in pins] + listed) + ([params["symbol"]] if params["symbol"] in of_name else [])
    seen = look(roster, want, db=R.handle(), now=now)
    rows, session = seen["rows"], R.last_session(now)
    at = R._et_day(seen["scan_at"])
    out = {
        "status": "ready", "reason": None, "session_close": R._iso(session),
        "scan_at": AT._et(datetime.fromtimestamp(seen["scan_at"], timezone.utc)) if at else None,
        "counts": _counts(roster, groups, rows), "groups": [_group(g, active[g["key"]], archived[g["key"]], rows) for g in groups],
        "params": params, "lookup": _lookup(params["symbol"], roster, rows, labels)}
    found = out["lookup"] and out["lookup"]["row"]
    extra = FUD.BLOCK_MAX + len(',"fud":') if fud_reader else 0
    room = AT.MAX_BYTES - AT.FRAME_SPARE - AT._size(dict(frame, **out)) - (extra if found else 0)
    served_rows = [_pin(p, rows[p["symbol"]], of_name[p["symbol"]], labels) for p in listed]
    page, shown = AT._page(served_rows, "", AT._page_no(asked), room, extra)
    out["list"] = {"group": params["group"], "status": params["status"], "page": {k: v for k, v in page.items() if k != "section"},
                   "rows": shown}
    return out


def _add_fud(out: dict) -> None:
    """The news claims, for their own readers only: in `facts`, on NEW rows of this one answer."""
    found = out["lookup"] and out["lookup"]["row"]
    shown = out["list"]["rows"] + ([found] if found else [])
    names = _symbols(shown)
    read = FUD.read_reports(R.handle(), names)
    links = FUD.read_links(R.handle(), FUD.picks(names, read))
    new = [dict(r, facts=f) for r, f in zip(shown, FUD.attach([r["facts"] for r in shown], read, links))]
    out["fud"] = FUD.head(read)
    if found:
        out["lookup"] = dict(out["lookup"], row=new.pop())
    out["list"] = dict(out["list"], rows=new)


def served(*, group: Any = None, status: Any = None, page: Any = None, symbol: Any = None, fud_reader: bool = False,
           now: Optional[datetime] = None) -> dict:
    """The tab's answer: every group's heading, and one page of one group. Never raises; a parameter it does not know = the
    default. `now` = a fixed clock (tests)."""
    at = now if now is not None else datetime.now(timezone.utc)
    params = {"group": None, "status": AT._pick(status, STATUSES, ACTIVE), "symbol": store.normalize(symbol)}
    out = _shell(params, at)
    try:
        ready = _view(store.read(), dict(params, group=group), page, at, out, fud_reader is True)
        if fud_reader is True:
            _add_fud(ready)
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("research watch: answer failed: %s", type(exc).__name__)
        return out
    out.update(ready)
    return out
