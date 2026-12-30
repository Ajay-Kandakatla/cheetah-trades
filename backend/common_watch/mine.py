"""Ajay's Watch List on the 👀 Watch List page (2026-12-29). Ajay: "When I am adding this to Watch now where are they going? I
need to have a Ajays watch list with removable button when I do the watch plus button please".

One read of the list the old board already keeps, in the old board's own order. Read only: a ➕ goes through that board's own
add route, a ✕ through this package's list-only DELETE (api.py). Never raises: a read that fails is `state: error` with the exception's class name, never an empty list."""
from __future__ import annotations

import logging
from types import SimpleNamespace

log = logging.getLogger("common_watch.mine")

TITLE = "Ajay's Watch List"
EMPTY_TEXT = "No names yet. ➕ Watch on a ticker chart or a Gajjala board adds one here."
REMOVE_LABEL, REMOVE_TITLE = "✕", "Take {sym} off your list only"
CHART_LABEL = "Chart"
INFO = (
    "These are the names you added with ➕ Watch, newest first. ✕ takes a name off this list only; the app may "
    "still seat it on the old board. The name leaves once the server confirms.",
    "It is the same list the old board keeps. Names the app seats by itself are not here; the old board shows them.",
    "The 5-minute chart is drawn from stored minute bars. Names on this list get them once the watch has read them, with "
    "EMA 9 / 21 / 50, VWAP, zones and the volume profile.",
    "On a strategy card the 5-minute view needs stored bars too. Names the 🚩 pass read have them; VWAP, zones and the "
    "profile show only when the watch also holds the name. Other names show their strategy's chart.",
    "Display only. Nothing here changes a rule, an alert or an order.")


def default_readers() -> SimpleNamespace:
    from chart_maps.gajjala_watch import colls as CO
    return SimpleNamespace(doc=lambda: CO.owner_doc(None, True))      # strict: a failed read raises, it is never "no names"


def _words() -> dict:
    from chart_maps.gajjala_watch import payload as PL
    return {"empty": EMPTY_TEXT, "remove_label": REMOVE_LABEL, "remove_title": REMOVE_TITLE, "chart_label": CHART_LABEL,
            "info": [*INFO, PL.full_hint()]}


def payload(now, rd=None) -> dict:
    """`now` is taken like every other answer of the page; nothing here depends on the clock."""
    try:
        from chart_maps.gajjala_watch import colls as CO
        from chart_maps.gajjala_watch import constants as WC
        from common_watch.adapters import _day as D
        doc = (rd or default_readers()).doc()
        added = CO.added_of(doc)
        names = CO.newest_first(CO.symbols_of(doc), CO.top_stamps(added, CO.moved_of(doc)))
        rows = [{"symbol": s, "added_at": D.iso_et(added.get(CO.fold(s)))} for s in names]
        return {"state": "ok", "title": TITLE, "count": len(rows), "max": WC.MAX_SYMBOLS, "rows": rows, "words": _words()}
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: his list not read: %s", type(exc).__name__)
        return {"state": "error", "reason": type(exc).__name__}
