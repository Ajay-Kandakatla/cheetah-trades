"""Common Watch: open list, closed folds, one card per ticker, history (spec 1.6 and 1.10, decisions D4 and D5,
2026-12-26). Pure. Totals are never cut; the rows sent are (constants.FOLD_ROWS_MAX)."""
from datetime import date
from typing import Optional

from . import constants as CC
from . import schema as SC
from . import states as ST

_HOME = {"missed": "stale", "invalidated": "failed"}       # an ended row never sits in the open list (spec 1.10)
_ALSO_KEYS = ("setup_key", "setup", "setup_words", "side", "state", "state_label")


def split(source: str, rows) -> tuple:
    """(open rows, folds[]). A fold row is one line; on a day source it carries no chart."""
    opened, held = [], {k: [] for k in SC.FOLD_KEYS}
    for r in rows:
        home = r["fold"] or _HOME.get(r["state"])
        if home == "forming" and r["state_label"] == SC.WATCHING_LABEL:
            r = {**r, "state_label": SC.FORMING_LABEL}              # the row says what it is, not only the fold's title
        (opened if home is None else held[home]).append(r)
    day = CC.PLAYBOOK[source] == "day"
    out = []
    for key, title in SC.FOLDS:
        if held[key]:
            sent = [{k: r[k] for k in SC.FOLD_ROW_KEYS} for r in held[key][:CC.FOLD_ROWS_MAX]]
            if day:
                sent = [{**r, "chart": None} for r in sent]
            out.append({"key": key, "title": title, "total": len(held[key]), "shown": len(sent), "rows": sent})
    return opened, out


def distinct(rows, top: Optional[dict]) -> tuple:
    """(at most CARDS_MAX cards, one per ticker, the top pick first; how many tickers the open list holds). Another setup
    or side on the same ticker goes to that card's `also_setups`."""
    ranked = ([top] if top is not None else []) + [r for r in rows if r is not top]
    cards: dict = {}
    for r in ranked:
        sym = r["symbol"]
        if sym not in cards:
            cards[sym] = {**r, "is_top": r is top, "also_setups": [], "also": []}
        else:
            cards[sym]["also_setups"].append({k: r[k] for k in _ALSO_KEYS})
    return list(cards.values())[:CC.CARDS_MAX], len(cards)


def blocked(source: str, rows, status: str) -> tuple:
    """(at most CARDS_MAX watch-only cards, how many tickers there are) of the rows that only a market in correction holds
    back (Ajay 2026-12-26: "watch-only charts in sections must be labeled blocked/forming, not A+"). Drawn as well as
    folded, in the list's own order. Each keeps its fold, so nothing can make it a pick. A list behind the last session
    draws none, and a row without a dated deal review never does."""
    if source not in CC.BLOCKED_CARDS or status != "last_session":
        return [], 0
    return distinct([{**r, "state_label": SC.BLOCKED_LABEL} for r in rows
                     if r["fold"] == "market_blocked" and r["block"] == "market" and r["state"] == "watching"
                     and (r["deal"] or {}).get("status") == "clear_reviewed"], None)


def cross_mark(blocks) -> None:
    """Fill `also` on the shown cards: the other sources showing the same ticker, with the side. In place. A blocked card
    reads the others' names but puts its own on none of them: it is no setup there."""
    seen: dict = {}
    sources = [s for b in blocks for s in b["sources"]]
    for s in sources:
        if s.get("playbook") == "long_term":  # research membership is not another setup
            continue
        for c in (c for c in s["cards"] if c["fold"] is None):
            seen.setdefault(c["symbol"], []).append({"source": s["key"], "name": s["name"], "side": c["side"]})
    for s in sources:
        for c in s["cards"]:
            c["also"] = [dict(x) for x in seen.get(c["symbol"], ()) if x["source"] != s["key"]]


def day_text(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%A %m-%d")


def history(judged: dict) -> Optional[dict]:
    """The one closed fold of a session that is over. Text rows only, and never the A+ word."""
    h = judged["history"]
    if not h or not h.get("rows"):
        return None
    rows = list(h["rows"])
    sent = [ST.unmarked({k: r.get(k) for k in SC.HISTORY_ROW_KEYS}) for r in rows[:CC.FOLD_ROWS_MAX]]
    return {"title": f"History · {day_text(h['trade_date'])}", "trade_date": h["trade_date"],
            "total": max(int(h.get("total") or 0), len(rows)), "shown": len(sent), "rows": sent}
