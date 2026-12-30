"""Daily Shortlist: one sent report -> the document to store, or `Refused`. Pure: no store, no clock, no lookup.

Every ticker, number and note has to stand in the report's own text. That works one way only: it cannot see a name left out, a
name in the wrong group, or another row's number. The page shows the full text for that. Nothing is upper-cased, trimmed,
reordered or rounded. `reported_at` and the top `source` are the sender's word and are not looked for in the text.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from daily_shortlist import constants as C

TOP_KEYS = ("v", "reported_at", "source", "data_as_of", "raw_text", "groups")
GROUP_FIELDS = ("stated", "note", "source", "as_of", "rows")
ROW_TEXTS = ("words", "trigger", "stop", "target")
ROW_FIELDS = ("symbol",) + ROW_TEXTS
_LETTER = r"[^\W\d_]"
_NOT_NEGATED = r"(?<!\b[Nn]o )(?<!\b[Nn]ot )"
_ET = ZoneInfo("America/New_York")           # the page shows every time in it


class Refused(Exception):
    """A report that is not stored, with its state and the text for the sender."""

    def __init__(self, state: str, text: str):
        super().__init__(state)
        self.state, self.text = state, text + C.NOTHING_SAVED


# ───────────────────────────────────────────── times
def parse_time(text: str) -> Optional[datetime]:
    """An ISO time with its offset, or None. Python 3.9 does not read a trailing `Z`."""
    try:
        at = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        return at if at.utcoffset() is not None else None
    except ValueError:
        return None


def utc_text(at: datetime) -> str:
    """`YYYY-MM-DDTHH:MM:SSZ`; as text it sorts by time."""
    return at.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat() + "Z"


# ───────────────────────────────────────────── is it in the text
def squash(text: str) -> str:
    return " ".join(text.split())


def has_symbol(symbol: str, raw: str) -> bool:
    """The ticker stands in the text by itself. A digit may follow it: he writes `TSEM130.83`."""
    return re.search(r"(?<![A-Za-z0-9.\-])" + re.escape(symbol) + r"(?![A-Za-z]|[.\-][A-Za-z])", raw) is not None


def has_text(text: str, raw: str) -> bool:
    """The words stand in the text, never as a part of a longer number, time, date or word, and never right after "no" or "not"."""
    t = squash(text)
    before = r"(?<![\d.])(?<!\d[,:/\-])" if re.match(r"[.,:/\-]?\d", t) else rf"(?<!{_LETTER})" if t[0].isalpha() else ""
    after = r"(?![.,:/\-]?\d)" if re.search(r"\d[.,:/\-]?\Z", t) else ""
    after += rf"(?!{_LETTER})" if t[-1].isalnum() else ""
    return re.search(_NOT_NEGATED + before + re.escape(t) + after, squash(raw)) is not None


# ───────────────────────────────────────────── the shape
def _shape(text: str) -> Refused:
    return Refused("bad_shape", text)


def _text(value: Any, where: str, most: int) -> str:
    if not isinstance(value, str):
        raise _shape(f"{where} has to be text.")
    if not value.strip():
        raise _shape(f"{where} is blank.")
    if len(value) > most:
        raise _shape(f"{where} is over {most} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _shape(f"{where} is not readable text.") from None
    return value


def _maybe(value: Any, where: str) -> Optional[str]:
    return None if value is None else _text(value, where, C.TEXT_MAX)


def _keys(value: Any, where: str, known: tuple, required: tuple) -> dict:
    """An object with every required key and no unknown one. An unknown key is not repeated back: it can be anything."""
    if not isinstance(value, dict):
        raise _shape(f"{where} has to be an object.")
    for key in required:
        if key not in value:
            raise _shape(f"{where} has no {key}.")
    if set(value) - set(known):
        raise _shape(f"{where} has a key that is not known.")
    return value


def _row(value: Any, where: str) -> dict:
    row = _keys(value, where, ROW_FIELDS, ("symbol",))
    return {"symbol": _text(row["symbol"], f"{where} symbol", C.TEXT_MAX),
            **{f: _maybe(row.get(f), f"{where} {f}") for f in ROW_TEXTS}}


def _group(value: Any, key: str) -> dict:
    group = _keys(value, f"The group {key}", GROUP_FIELDS, GROUP_FIELDS)
    stated, rows = group["stated"], group["rows"]
    if not isinstance(stated, bool):
        raise _shape(f"{key} stated has to be true or false.")
    if not isinstance(rows, list):
        raise _shape(f"{key} rows has to be a list.")
    if len(rows) > C.ROWS_MAX:
        raise _shape(f"{key} has more than {C.ROWS_MAX} rows.")
    if rows and not stated:
        raise _shape(f"{key} is sent as not stated and has rows.")
    return {"stated": stated, **{f: _maybe(group[f], f"{key} {f}") for f in ("note", "source", "as_of")},
            "rows": [_row(r, f"{key} row {i}") for i, r in enumerate(rows, 1)]}


def _content(body: Any) -> dict:
    top = _keys(body, "The report", TOP_KEYS, TOP_KEYS)
    if type(top["v"]) is not int or top["v"] != C.VERSION:
        raise _shape(f"The report v has to be {C.VERSION}.")
    texts = {"reported_at": _text(top["reported_at"], "reported_at", C.TEXT_MAX), "source": _text(top["source"], "source", C.TEXT_MAX),
             "data_as_of": _maybe(top["data_as_of"], "data_as_of"), "raw_text": _text(top["raw_text"], "raw_text", C.RAW_MAX)}
    groups = top["groups"]
    if isinstance(groups, dict):
        for key in C.GROUP_KEYS:
            if key not in groups:
                raise _shape(f"The group {key} is missing. An empty group is sent with an empty rows list.")
    groups = _keys(groups, "groups", C.GROUP_KEYS, C.GROUP_KEYS)
    return {"v": C.VERSION, **texts, "groups": {key: _group(groups[key], key) for key in C.GROUP_KEYS}}


# ───────────────────────────────────────────── the report against its own text
def _symbols(key: str, rows: list) -> None:
    from chart_maps.gajjala.store import broker_symbol           # lazy: the store module is large
    seen = set()
    for row in rows:
        symbol = row["symbol"]
        if broker_symbol(symbol) != symbol or any(c.isdigit() for c in symbol):
            raise Refused("bad_symbol", f"{key}: {symbol} is not a ticker as this list writes them.")
        if symbol in seen:
            raise Refused("duplicate", f"{key}: {symbol} is there twice.")
        seen.add(symbol)


def _in_report(content: dict) -> None:
    raw = content["raw_text"]

    def need(found: bool, where: str, value: str) -> None:
        if not found:
            raise Refused("not_in_report", f"{where}: {value} is not in the report's text.")
    if content["data_as_of"] is not None:
        need(has_text(content["data_as_of"], raw), "data_as_of", content["data_as_of"])
    for key, group in content["groups"].items():
        for row in group["rows"]:
            need(has_symbol(row["symbol"], raw), key, row["symbol"])
            for field in ROW_TEXTS:
                if row[field] is not None:
                    need(has_text(row[field], raw), f"{key} {row['symbol']} {field}", row[field])
        for field in ("note", "source", "as_of"):
            if group[field] is not None:
                need(has_text(group[field], raw), f"{key} {field}", group[field])


def digest(content: dict) -> str:
    text = json.dumps({k: content[k] for k in TOP_KEYS}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_report(body: dict, now: datetime) -> dict:
    """The whole document, or `Refused(state, text)`: bad_shape, bad_time, bad_symbol, duplicate or not_in_report."""
    content = _content(body)
    at = parse_time(content["reported_at"])
    if at is None:
        raise Refused("bad_time", "reported_at has to be a date and time with its offset, as 2026-12-30T08:10:00-05:00.")
    try:
        _id = utc_text(at)
        at.astimezone(_ET)
    except OverflowError:
        raise Refused("bad_time", "reported_at cannot be read as a time.") from None
    if at > now:
        raise Refused("bad_time", "reported_at is later than now.")
    for key, group in content["groups"].items():
        _symbols(key, group["rows"])
    _in_report(content)
    return {"_id": _id, **content, "received_at": utc_text(now), "digest": digest(content)}
