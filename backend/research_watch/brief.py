"""🔬 Research Watch List: the roster for Dot's read-only MCP (build spec 2026-12-28 §3.6). Built and tested; NOT registered there.

`read_board(rdb, now, limit, body)` answers in the shape of `mcp_rs.lists` (`_result`, `_page`), so adding it to `list_board` later is
a new board name and nothing else. One row per NAME, its groups inside it, from the same `tab.look` as the tab.

It carries no news claim, no history and no archived pin: a count says how many are archived. Pages are cut under the MCP's own size
limit, and the cursor holds the roster's newest change and the scan's stamp, so a changed roster answers `cursor_expired`.
A roster that cannot be read is a `fault`, never an empty list.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from analyst_targets import overlap as OVERLAP
from analyst_targets import read as R
from mcp_rs import envelope as E
from mcp_rs import lists as L
from sepa import analyst_targets as T

from . import store
from . import tab as TAB

BOARD = TAB.TAB_KEY
MEASURED = "not measured"
EMPTY_NOTE = "nothing is pinned yet"
ALL_ARCHIVED_NOTE = "every pin is archived"
NOW_NOTE = ("`now` says whether a name meets the cohort rules today. It is a label: a pin stays on the list whatever it says. Unknown is "
            "never a pass.")
NEWS_NOTE = "news claims are not part of this list; risk_line holds dated company facts only"
CURRENCY_NOTE = "target " + OVERLAP.NO_CURRENCY + ", so a foreign listing can show a false gap"
SOURCE = {"board": BOARD, "sub": None, "side": None, "engine": "research_watch.tab.look",
          "collections": [store.PINS_COLL, store.GROUPS_COLL, "scan_runs", "candidate_snapshots", "price_cache"]}
NULLS = {                                             # (the block inside a row, or None for the row itself) -> {field: why}
    None: {"name": "no company name is stored", "review": "not reviewed yet"},
    "review": {"note": "the review has no note"},
    "price": {k: "no usable stored close" for k in ("value", "day")},
    "adr": dict({k: "no dated figure in the scan archive" for k in ("tab", "tab_day")},
                **{k: "our stored bars cannot answer" for k in ("bars", "bars_day")}),
    "cap": {k: "no market cap on file" for k in ("value", "day")},
    "sales": {"score": "no usable score on file", "day": "no sales read on file", "weak_base": "the sales check did not pass"},
    "target": dict({k: "no target copy on file" for k in ("mean", "copy_day")}, discount_text="no price and target to compare"),
}


def _row(symbol: str, seen: dict, pins: List[dict], active: List[dict], labels: dict) -> dict:
    """`pins` = every pin of the name, `active` = its active ones in the groups' order."""
    f, ctx, first = seen["facts"], seen["facts"]["context"], active[0]
    flags = {x["key"]: x for p in active for x in TAB.flags_of(p)}
    note = next((p["listing_note"] for p in active if p.get("listing_note")), None)
    return {
        "symbol": symbol, "name": f["name"], "groups": [{"key": p["group"], "label": labels[p["group"]]} for p in active],
        "reason": first.get("reason"), "other_reasons_n": len({p.get("reason") for p in active} - {first.get("reason")}),
        "added": min((d for d in (TAB._iso_day(p.get("added_at")) for p in active) if d), default=None),
        "review": TAB.latest_review(pins), "flags": list(flags.values()),
        "listing": seen["listing"]["text"] if note is None or note in seen["listing"]["text"] else "%s. %s" % (seen["listing"]["text"], note),
        "now": {"state": seen["now"]["state"], "text": seen["now"]["text"], "days": seen["now"]["days_text"]}, "strict": seen["strict"],
        "price": {"value": f["price"]["value"] if f["price"] else None, "day": f["price"]["as_of"] if f["price"] else None},
        "adr": {"tab": ctx["adr_pct"], "tab_day": ctx["adr_as_of"], "bars": ctx["adr_bars_pct"], "bars_day": ctx["adr_bars_day"]},
        "cap": {"value": ctx["market_cap"], "day": ctx["market_cap_as_of"]},
        "sales": {"state": f["sales"]["state"], "score": f["sales"]["score"], "day": f["sales"]["source_day"],
                  "weak_base": seen["now"]["weak_base"]},
        "target": {"mean": f["target"]["mean"], "copy_day": f["target"]["fetched_day"],
                   "discount_text": f["math"]["discount_text"] if f["math"] else None, "coverage": f["target"]["coverage"]["text"],
                   "split_basis": f["basis"]["text"] if f["basis"] else "no target on file, so no split basis to judge"},
        "risk_line": f["risk"]["line"], "chart_text": seen["chart"]["text"]}


def _null_reasons(rows: List[dict]) -> dict:
    out = {}
    for block, why in NULLS.items():
        part = rows if block is None else [r[block] for r in rows]
        out.update(L._null_reasons(part, why, "rows[]" if block is None else "rows[].%s" % block))
    return out


def _stamp(roster: dict, scan_at: Any) -> str:
    """The roster's newest change, archived pins included, and the scan's stamp."""
    changed = [at for at in (T._instant(p.get("updated_at")) for p in roster["pins"]) if at is not None]
    return "%s|%s" % (L._iso(max(changed, default=None)), L._iso(scan_at))


def read_board(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    """One page of the active names. `body` = the decoded cursor, or None for the first page."""
    empty = {"board": BOARD, "measured": MEASURED, "rows": [], "page": L._paging().page_block(limit, 0, 0, False, None)}
    try:
        roster = store.read(db=rdb)
        groups = TAB.groups_of(roster)
        by_group = TAB.pins_in(roster, groups, TAB.ACTIVE)
        active = [p for g in groups for p in by_group[g["key"]]]
        seen = TAB.look(roster, TAB._symbols(active), db=rdb, now=now)
    except R.StoreDown:
        return L._result("fault", data=empty, source=SOURCE, error=E.err("source_fault", TAB.ERROR_TEXT))
    archived = len(roster["pins"]) - len(active)
    if not active:
        if body is not None:
            raise L._paging().CursorError("cursor_expired", L.EXPIRED_TEXT)
        note = ALL_ARCHIVED_NOTE if archived else EMPTY_NOTE
        return L._result("no_data", data=dict(empty, archived_n=archived), source=SOURCE, notes=[note], null_reasons={"data.rows": note})
    mine: dict = {}
    for p in roster["pins"]:
        mine.setdefault(p["symbol"], []).append(p)
    labels = {g["key"]: g["label"] for g in groups}
    rows = [_row(s, row, mine[s], [p for p in active if p["symbol"] == s], labels) for s, row in seen["rows"].items()]
    header = {"board": BOARD, "label": TAB.TAB_LABEL, "measured": MEASURED, "archived_n": archived}

    def make_data(part: list, page: dict) -> dict:
        return {**header, "rows": part, "page": page}

    served, _, data = L._page(BOARD, rows, lambda r: r["symbol"], _stamp(roster, seen["scan_at"]), limit, body, make_data)
    fresh = {"scan_generated_at": L._iso(seen["scan_at"]), "scan_age_sec": L._age_sec(seen["scan_at"], now),
             "session_close": R._iso(R.last_session(now))}
    nulls = _null_reasons(served)
    if seen["scan_at"] is None:
        nulls.update({"freshness.scan_generated_at": TAB.Q.NO_SCAN_TEXT, "freshness.scan_age_sec": TAB.Q.NO_SCAN_TEXT})
    return L._result("ok", data=data, coverage={"names_n": len(rows), "pins_n": len(active), "archived_n": archived}, freshness=fresh, source=SOURCE,
                     notes=[TAB.HEADLINE, NOW_NOTE, NEWS_NOTE, CURRENCY_NOTE], null_reasons=nulls)
