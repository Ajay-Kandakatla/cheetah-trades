"""Daily Shortlist: the answer of the page's GET. Every group and row is copied from the stored report, in its order.

Nothing is looked up, filled in, ranked or left out. All nine groups are always there, empty ones too.
States: ready, empty, not_found, off, error."""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from daily_shortlist import constants as C
from daily_shortlist import store
from daily_shortlist.check import ROW_FIELDS, parse_time

ET = ZoneInfo("America/New_York")


def _when(text: str) -> str:
    return parse_time(text).astimezone(ET).strftime("%Y-%m-%d %H:%M ET")


def _answer(state: str, text: Optional[str] = None, report: Optional[dict] = None, history=(), total: int = 0) -> dict:
    return {"v": C.VERSION, "title": C.TITLE, "words": dict(C.WORDS), "state": state, "text": text, "report": report,
            "history": list(history), "history_total": total}


def closed(state: str) -> dict:
    """`off` and `error`: the same shape with nothing in it."""
    return _answer(state, C.ERROR_TEXT if state == "error" else None)


def _group(key: str, label: Optional[str], group: dict) -> dict:
    return {"key": key, "label": label, "stated": group["stated"], "note": group["note"], "source": group["source"],
            "as_of": group["as_of"], "rows": [{f: row[f] for f in ROW_FIELDS} for row in group["rows"]]}


def _report(doc: dict, now: datetime, is_latest: bool) -> dict:
    today = parse_time(doc["reported_at"]).astimezone(ET).date() == now.astimezone(ET).date()
    return {"id": doc["_id"], "when": _when(doc["reported_at"]), "source": doc["source"], "data_as_of": doc["data_as_of"],
            "received": _when(doc["received_at"]), "is_latest": is_latest, "today": today, "day_text": None if today else C.OLD_TEXT,
            "raw_text": doc["raw_text"],
            "sections": [{"key": key, "title": title, "groups": [_group(k, label, doc["groups"][k]) for k, label in groups]}
                         for key, title, groups in C.SECTIONS]}


def _line(doc: dict) -> dict:
    return {"id": doc["_id"], "when": _when(doc["reported_at"]), "source": doc["source"],
            "names": sum(len(g["rows"]) for g in doc["groups"].values())}


def payload(now: datetime, report: Optional[str] = None, db=None) -> dict:
    """The newest report, or the one asked for by its id. An id that is not stored is `not_found`, never another report."""
    db = store.read_db() if db is None else db
    ok, doc = store.latest(db) if report is None else store.get(db, report)
    listed, value = store.history(db) if ok else (False, None)
    if not listed:
        return closed("error")
    docs, total = value
    lines = [_line(d) for d in docs]
    if doc is not None:
        return _answer("ready", None, _report(doc, now, bool(lines) and lines[0]["id"] == doc["_id"]), lines, total)
    if report is not None:
        return _answer("not_found", C.NOT_FOUND_TEXT, None, lines, total)
    return _answer("empty", C.EMPTY_TEXT + ("" if C.WRITES_ON is True else C.WRITES_OFF_TEXT), None, lines, total)
