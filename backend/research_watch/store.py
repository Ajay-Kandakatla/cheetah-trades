"""🔬 Research Watch List: the roster store (build spec 2026-12-28 §3.1, §3.2). The only module of the package that may write.

Two collections, both keyed by `_id`: a group, and a pin (one name in one group). A pin stays until the owner archives it.
Archiving flips `status`; the document stays, and adding the name again brings the same document back. Only membership and the
owner's words are stored: no market figure, no account, no address. `by` is the word `owner`: one person can write.

Every write is one `update_one`: a first add is `$setOnInsert` with `upsert=True`, a change is `$set` filtered on `_id` and `rev`.
`WRITES_ON` False closes `act` before anything is opened, and `_write_db` refuses on its own as well.
Callers use `store.act(...)` and `store.read(...)` through the module, so a patch of the module reaches them.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, List, Optional

from pymongo.errors import DuplicateKeyError

from analyst_targets import read as R
from mcp_rs.tools import SYMBOL_RE

log = logging.getLogger("research_watch.store")

PINS_COLL, GROUPS_COLL = "research_watch_pins", "research_watch_groups"
WRITES_ON = False                                   # HIS CALL §7 #1
SYMBOLS_MAX, GROUPS_MAX, DOCS_MAX = 200, 40, 2000   # HIS CALL §7 #12: distinct active names, groups, all pin documents
REASON_MAX, NOTE_MAX, LABEL_MAX, HISTORY_MAX = 280, 500, 60, 50
ACTS = ("add", "archive", "review", "reason", "add_group")

OWNER = "owner"
TRIES = 3                                           # a change that lost its `rev` is read and tried again, this often in all
ORDER_STEP = 10                                     # a new theme goes after the last group

_FIELDS = {"add": ("symbol", "group", "reason"), "archive": ("symbol", "group", "note"), "review": ("symbol", "group", "note"),
           "reason": ("symbol", "group", "reason"), "add_group": ("label",)}
_SHAPE_RE = re.compile(r"[A-Z][A-Z0-9]*(?:[.\-][A-Z0-9]+)?")
_CLASS_RE = re.compile(r"([A-Z][A-Z0-9]*)\.([ABC])")
_GROUP_RE = re.compile(r"\w{1,%d}" % LABEL_MAX)
_WORD_RE = re.compile(r"[^\W_]+")

OFF_TEXT = "Read only for now. Nothing was saved."
ERROR_TEXT = "The store did not confirm this. Read the list again before you try once more."
BAD_ACT_TEXT = "This request is not one the list knows. Nothing was saved."
BAD_SYMBOL_TEXT = "That is not a ticker this list can store. Nothing was saved."
BAD_GROUP_TEXT = "There is no such group. Nothing was saved."
BAD_REASON_TEXT = f"A reason is needed, up to {REASON_MAX} characters. Nothing was saved."
BAD_NOTE_TEXT = f"A note can hold up to {NOTE_MAX} characters. Nothing was saved."
BAD_LABEL_TEXT = f"A theme needs a name with letters or digits, up to {LABEL_MAX} characters. Nothing was saved."
ALREADY_TEXT = "Already pinned in this group. Your reason was not saved; use Edit reason."
IS_ARCHIVED_TEXT = "This pin is archived. Re-pin it first."
ABSENT_TEXT = "There is no such pin in this group. Nothing was saved."
FULL_NAMES_TEXT = f"The list holds {SYMBOLS_MAX} names, which is its limit. Archive one first."
FULL_DOCS_TEXT = f"The store holds {DOCS_MAX} pins, archived ones included, which is its limit. Nothing was saved."
FULL_GROUPS_TEXT = f"The list holds {GROUPS_MAX} groups, which is its limit. Nothing was saved."


class _Refused(Exception):
    """A request that ends before any write, with its state and text."""

    def __init__(self, state: str, text: str):
        super().__init__(state)
        self.state, self.text = state, text


# ───────────────────────────────────────────── the shapes
def normalize(raw: Any) -> Optional[str]:
    """The stored spelling of a ticker, or None. Class A, B and C take a dash (`ZZM.A` -> `ZZM-A`); a unit or a warrant keeps
    its dot (`ZZU.U`, `ZZC.WS`), as our stores spell them. A ticker the stores do not know is still a ticker here."""
    if not isinstance(raw, str) or not raw.isascii():
        return None
    s = raw.strip().upper()
    m = _CLASS_RE.fullmatch(s)
    if m:
        s = f"{m.group(1)}-{m.group(2)}"
    return s if SYMBOL_RE.fullmatch(s) and _SHAPE_RE.fullmatch(s) else None


def pin_id(group: str, symbol: str) -> str:
    return f"{group}|{symbol}"


def new_pin(group: str, symbol: str, *, reason: str, now: datetime, by: str, rank: Optional[int] = None, asked: Optional[str] = None,
            listing_note: Optional[str] = None, flags=(), origin: Optional[dict] = None) -> dict:
    """The whole document of a new pin. The seed builds its pins here too, so there is one shape."""
    return {"_id": pin_id(group, symbol), "group": group, "symbol": symbol, "status": "active", "rank": rank, "reason": reason,
            "asked": asked, "listing_note": listing_note, "flags": list(flags), "origin": origin,
            "added_at": now, "added_by": by, "repinned_at": None, "archived_at": None, "archive_note": None,
            "review": None, "updated_at": now, "rev": 1, "history": []}


def new_group(key: str, label: str, *, kind: str, order: int, now: datetime, by: str) -> dict:
    return {"_id": key, "label": label, "kind": kind, "order": order, "note": None, "created_at": now, "by": by}


def group_key(label: str) -> str:
    """The label's letters and digits joined by `_`."""
    return "_".join(_WORD_RE.findall(label.lower()))


def as_utc(at: datetime) -> datetime:
    """Mongo hands back a UTC time without its zone."""
    return at.astimezone(timezone.utc) if at.tzinfo else datetime.combine(at.date(), at.time(), timezone.utc)


def pin_order(pin: dict) -> tuple:
    """The order inside a group: rank first, then the day it was added, then the ticker. No market figure is in it."""
    rank, at = pin.get("rank"), pin.get("added_at")
    return (rank is None, rank or 0, as_utc(at).timestamp() if isinstance(at, datetime) else 0.0, str(pin.get("symbol")))


# ───────────────────────────────────────────── reading
def read(db=None) -> dict:
    """{"groups": [...], "pins": [...]}: every group in its order and every pin, archived ones too, in `pin_order`, without
    `history`. Two finds. A store that cannot be read raises `R.StoreDown`; it is never an empty roster."""
    try:
        d = R.handle() if db is None else db
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("research watch: no read handle: %s", type(exc).__name__)
        raise R.StoreDown(R.STORE_DOWN_TEXT) from None
    groups = R._find(d, GROUPS_COLL, {}, {"label": 1, "kind": 1, "order": 1, "note": 1, "created_at": 1, "by": 1})
    pins = [{k: v for k, v in p.items() if k != "history"} for p in R._find(d, PINS_COLL, {}, {"history": 0})]
    return {"groups": sorted(groups, key=lambda g: (g.get("order") or 0, str(g.get("_id")))), "pins": sorted(pins, key=pin_order)}


# ───────────────────────────────────────────── writing
def _write_db():
    """The app's own database handle. Refuses while `WRITES_ON` is not True: a second lock behind `off`."""
    if WRITES_ON is not True:
        raise PermissionError("research watch: writing is switched off")
    from sepa import prices
    coll = prices._get_mongo()
    if coll is None:
        raise RuntimeError("research watch: no database")
    return coll.database


def act(body: Any, *, now: datetime, db=None) -> dict:
    """One edit by the owner: {"state", "text", "symbol", "group"}. Never raises. `added`, `archived` and the like are answered
    only after the store confirmed the write."""
    if WRITES_ON is not True:
        return {"state": "off", "text": OFF_TEXT, "symbol": None, "group": None}
    out = {"state": "error", "text": ERROR_TEXT, "symbol": None, "group": None}
    try:
        name = body.get("act") if isinstance(body, dict) else None
        if not isinstance(name, str) or name not in ACTS or set(body) - {"act", *_FIELDS[name]}:
            raise _Refused("bad_act", BAD_ACT_TEXT)
        at = as_utc(now)
        if name == "add_group":
            out["state"], out["text"] = _add_group(body, at, db, out)
            return out
        symbol, group = normalize(body.get("symbol")), _group(body.get("group"))
        out.update(symbol=symbol, group=group)
        if name == "add":
            out["state"], out["text"] = _add(body, symbol, group, at, db)
        else:
            out["state"], out["text"] = _edit(name, body, symbol, group, at, db)
    except _Refused as no:
        out.update(state=no.state, text=no.text)
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("research watch: an edit failed: %s", type(exc).__name__)
        out.update(state="error", text=ERROR_TEXT)
    return out


def _group(raw: Any) -> Optional[str]:
    return raw if isinstance(raw, str) and _GROUP_RE.fullmatch(raw) else None


def _text(raw: Any, most: int) -> Optional[str]:
    """The text without its outer blanks, or None when it is missing, blank or too long. Never cut."""
    s = raw.strip() if isinstance(raw, str) else ""
    return s if 0 < len(s) <= most else None


def _reason(body: dict) -> str:
    text = _text(body.get("reason"), REASON_MAX)
    if text is None:
        raise _Refused("bad_reason", BAD_REASON_TEXT)
    return text


def _note(body: dict) -> Optional[str]:
    raw = body.get("note")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    text = _text(raw, NOTE_MAX)
    if text is None:
        raise _Refused("bad_act", BAD_NOTE_TEXT)
    return text


def _open(db):
    return _write_db() if db is None else db


def _save(pins, doc: dict, now: datetime, name: str, said: Optional[str], **fields) -> bool:
    """One change of an existing pin. False = somebody else changed it first: read it again."""
    rev = doc["rev"]
    history = ((doc.get("history") or []) + [{"at": now, "act": name, "by": OWNER, "text": said}])[-HISTORY_MAX:]
    done = pins.update_one({"_id": doc["_id"], "rev": rev}, {"$set": dict(fields, updated_at=now, rev=rev + 1, history=history)})
    return done.matched_count == 1


def _insert(coll, doc: dict) -> bool:
    """One first add. False = the document is there already, also when two adds met."""
    try:
        done = coll.update_one({"_id": doc["_id"]}, {"$setOnInsert": {k: v for k, v in doc.items() if k != "_id"}}, upsert=True)
    except DuplicateKeyError:
        return False
    return done.upserted_id is not None


def _room(pins, symbol: str, *, new: bool) -> None:
    rows: List[dict] = list(pins.find({}, {"symbol": 1, "status": 1}))
    names = {r.get("symbol") for r in rows if r.get("status") == "active"}
    if symbol not in names and len(names) >= SYMBOLS_MAX:
        raise _Refused("full", FULL_NAMES_TEXT)
    if new and len(rows) >= DOCS_MAX:
        raise _Refused("full", FULL_DOCS_TEXT)


def _add(body: dict, symbol: Optional[str], group: Optional[str], now: datetime, db) -> tuple:
    if symbol is None:
        raise _Refused("bad_symbol", BAD_SYMBOL_TEXT)
    if group is None:
        raise _Refused("bad_group", BAD_GROUP_TEXT)
    reason = _reason(body)
    d = _open(db)
    if d[GROUPS_COLL].find_one({"_id": group}) is None:
        raise _Refused("bad_group", BAD_GROUP_TEXT)
    typed, pins = body["symbol"].strip(), d[PINS_COLL]
    for _ in range(TRIES):
        doc = pins.find_one({"_id": pin_id(group, symbol)})
        if doc is None:
            _room(pins, symbol, new=True)
            if _insert(pins, new_pin(group, symbol, reason=reason, now=now, by=OWNER,
                                     asked=typed if typed.upper() != symbol else None)):
                return "added", f"{symbol} is pinned. It stays until you archive it."
        elif doc["status"] == "active":
            return "already", ALREADY_TEXT
        else:
            _room(pins, symbol, new=False)
            if _save(pins, doc, now, "add", doc.get("reason"), status="active", reason=reason, repinned_at=now,
                     archived_at=None, archive_note=None):
                return "repinned", f"{symbol} is pinned again, with its first added date."
    raise RuntimeError("the pin kept changing")


def _edit(name: str, body: dict, symbol: Optional[str], group: Optional[str], now: datetime, db) -> tuple:
    """archive, review and reason: a change of a pin that exists."""
    said = _reason(body) if name == "reason" else _note(body)
    if symbol is None or group is None:                         # no pin can have such an `_id`
        raise _Refused("absent", ABSENT_TEXT)
    pins = _open(db)[PINS_COLL]
    for _ in range(TRIES):
        doc = pins.find_one({"_id": pin_id(group, symbol)})
        if doc is None:
            raise _Refused("absent", ABSENT_TEXT)
        if doc["status"] != "active":
            if name == "archive":
                return "already_archived", "This pin is archived already. Your note was not saved." if said else "This pin is archived already."
            return "is_archived", IS_ARCHIVED_TEXT
        if name == "archive":
            if _save(pins, doc, now, name, said, status="archived", archived_at=now, archive_note=said):
                return "archived", f"{symbol} is archived. It stays on file and can be pinned again."
        elif name == "review":
            if _save(pins, doc, now, name, said, review={"at": now, "note": said}):
                return "reviewed", f"{symbol} is marked as reviewed."
        elif _save(pins, doc, now, name, doc.get("reason"), reason=said):      # the old reason goes to `history`
            return "saved", f"The reason for {symbol} is saved."
    raise RuntimeError("the pin kept changing")


def _add_group(body: dict, now: datetime, db, out: dict) -> tuple:
    label = _text(body.get("label"), LABEL_MAX)
    key = _group(group_key(label)) if label else None
    if key is None:
        raise _Refused("bad_label", BAD_LABEL_TEXT)
    out["group"] = key
    groups = _open(db)[GROUPS_COLL]
    rows = list(groups.find({}, {"order": 1}))
    if not any(g["_id"] == key for g in rows):
        if len(rows) >= GROUPS_MAX:
            raise _Refused("full", FULL_GROUPS_TEXT)
        order = max([g.get("order") or 0 for g in rows], default=0) + ORDER_STEP
        if _insert(groups, new_group(key, label, kind="theme", order=order, now=now, by=OWNER)):
            return "added", f"The theme {label} is added."
    return "already", "There is a group with this name already."
