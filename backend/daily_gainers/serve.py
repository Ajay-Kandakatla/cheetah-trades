"""The list answer: one stored doc -> what the page prints. Every word the page shows about a session is written here, with
its date. READ ONLY: one find, no provider, no build. Never raises: a fault is `state: error`.

A list whose session is not the last completed one is never under `rows`: it goes to `last_good`, which the page keeps in a
fold marked as not current."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Optional

from daily_gainers import blocks as BL
from daily_gainers import constants as C
from daily_gainers import session as SS
from daily_gainers import store

log = logging.getLogger("daily_gainers.serve")

READY, PENDING, STALE, NEVER = "ready", "pending", "stale", "never"
OFF, OWNER_ONLY, ERROR = "off", "owner_only", "error"
PENDING_TEXT = "The {day} list is not built yet. Due before {due} ET {due_day}."
STALE_TEXT = "The {day} list is missing."
NEVER_TEXT = "No list stored yet."
NIGHTLY_OFF_TEXT = " The nightly build is off."
OFF_TEXT, OWNER_ONLY_TEXT, ERROR_TEXT = "Switched off.", "Owner only.", "The list could not be read."
CLOSED_TEXT = {OFF: OFF_TEXT, OWNER_ONLY: OWNER_ONLY_TEXT, ERROR: ERROR_TEXT}

GROUP_WORDS = {
    "not_final": ("Not confirmed final",
                  "These bars cannot be shown to be from after the {day} close, so they are not ranked. Only names "
                  "that would have made the list are shown."),
    "split_held": ("Held: split not proven",
                   "A split or a scale jump sits between the two closes and the prices are not proven adjusted."),
    "no_session_bar": ("No session bar",
                       "Our price store has no {day} bar for these names, but other stored data shows they moved. No % is "
                       "given. The price and dollar-volume filters were not checked."),
}
ROW_KEYS = ("rank", "symbol", "close", "prev_close", "chg_pct", "volume", "dollar_vol", "bar_state", "bar_as_of", "flags",
            "chips")
PROFILE_KEYS = ("timeframe", "label", "bars", "poc", "val", "vah", "buy", "sell", "px_dp", "method_text")
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


# ── small words ──────────────────────────────────────────────────────────────────────────────────────────────────
def mmdd(x) -> str:
    from common_watch import frames as F
    return F.mmdd(x)


def price(v) -> str:
    """4 decimals under $1, else 2."""
    v = float(v)
    return f"{v:.4f}" if v < 1 else f"{v:.2f}"


def _et(now: datetime) -> datetime:
    from catalysts.medical import reaction as RX
    return RX.as_et(now)


def _jump(blocks: dict) -> str:
    """" on 12-11": the day the build noted beside `scale_break`; "" when it noted none."""
    m = _ISO_DAY.search(str(blocks.get("note") or ""))
    return f" on {mmdd(m.group(0))}" if m else ""


# ── one row ──────────────────────────────────────────────────────────────────────────────────────────────────────
def block_status_text(item: dict, session: str) -> str:
    """The status of one block, always with the day it was read at."""
    day = mmdd(session)
    if item["status"] == "intact":
        return f"intact at the {day} close"
    if item["status"] == "broken":
        return f"broken {mmdd(item['broken_on'])}, read at the {day} close"
    if item.get("reason") == "no_later_close":
        return f"too new to judge at the {day} close"
    return f"could not be judged at the {day} close"


def zone_line(blocks: dict, session: str) -> dict:
    """{"status", "text"}: the nearest not-broken block, or why there is none."""
    day, state = mmdd(session), blocks["state"]
    if state == "none" and not BL.enough_bars(blocks["scan_bars"]):
        return {"status": "none", "text": f"Too few daily bars to look for an order block: {blocks['scan_bars']} to {day}"}
    if state == "none":
        return {"status": "none", "text": f"No order block in {blocks['scan_bars']} daily bars to {day}"}
    if state == "no_bars":
        return {"status": "no_bars", "text": f"No confirmed daily bars to {day}"}
    if state == "scale_break":
        return {"status": "scale_break", "text": f"Order blocks not computed: price scale jump{_jump(blocks)}"}
    if state != "ok":
        return {"status": "error", "text": "Order blocks could not be computed"}
    if blocks["nearest"] is None:
        return {"status": "broken", "text": f"Order blocks: {blocks['found']} found, all broken by the {day} close"}
    b = blocks["items"][blocks["nearest"]]
    n = b["age_sessions"]
    return {"status": b["status"],
            "text": (f"Order block {price(b['lo'])}–{price(b['hi'])} · daily bars · formed {mmdd(b['formed'])} "
                     f"({n} {'session' if n == 1 else 'sessions'} before {day}) · {block_status_text(b, session)} · "
                     f"broken by a daily close under {price(b['invalidation'])}")}


def profile_line(profile: Optional[dict], blocks: dict) -> str:
    """The three profile prices with their source, or why there is no profile (the same reason the blocks have)."""
    if profile is not None:
        return (f"POC {price(profile['poc'])} · VAL {price(profile['val'])} · VAH {price(profile['vah'])} · "
                f"{profile['label']}")
    if blocks["state"] == "no_bars":
        return "No volume profile: no confirmed daily bars"
    if blocks["state"] == "scale_break":
        return f"No volume profile: price scale jump{_jump(blocks)}"
    return "No volume profile: could not be computed"


def _row(row: dict, session: str) -> dict:
    out = {k: row[k] for k in ROW_KEYS}
    p = row["profile_daily"]
    out.update(zone_line=zone_line(row["blocks"], session),
               profile_daily=None if p is None else {k: p[k] for k in PROFILE_KEYS},
               profile_line=profile_line(p, row["blocks"]))
    return out


# ── one doc ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _coverage(doc: dict) -> dict:
    c, day, ranked = doc["coverage"], mmdd(doc["session"]), len(doc["rows"])
    if doc["source"] == C.SOURCE_GROUPED:
        text = f"{c['both']:,} listed names, whole market."
    elif c["state"] == "thin":
        more = f" {c['no_session_bar']:,} more have no {day} bar." if c["no_session_bar"] else ""
        text = (f"Thin coverage: {c['closed']:,} of {c['both']:,} stored names have a confirmed {day} close.{more} "
                "Not the whole market.")
    else:
        text = f"{c['both']:,} stored names, all with a confirmed {day} close. Not the whole market."
    if c["exchange_missing"] > 0:
        text += f" Exchange not on file for {c['exchange_missing']} of the {ranked} ranked."
    return {"state": c["state"], "text": text}


def _finality(doc: dict) -> Optional[dict]:
    """When the ranked closes were stored. None when nothing is ranked, so there is no time to print."""
    f = doc["finality"]
    if f["state"] == C.FINAL:
        return {"state": f["state"], "text": "Final bars."}
    from catalysts.medical import reaction as RX
    a, b = RX.as_et(f["first_as_of"]), RX.as_et(f["last_as_of"])
    if a is None or b is None:
        return None
    text = f"Closes stored {a:%m-%d %H:%M}"
    if a.date() != b.date():
        text += f" to {b:%m-%d %H:%M}"
    elif f"{a:%H:%M}" != f"{b:%H:%M}":
        text += f" to {b:%H:%M}"
    return {"state": f["state"], "text": text + " ET. Volume can still change."}


def _groups(doc: dict) -> list:
    out, day = [], mmdd(doc["session"])
    for key in C.GROUP_KEYS:
        title, note = GROUP_WORDS[key]
        g = doc["groups"][key]
        out.append({"key": key, "title": title, "note": note.format(day=day), "total": g["total"], "rows": list(g["rows"])})
    return out


def notes(doc: Optional[dict] = None) -> list:
    """How the list works. Every number is read from the constant that enforces it. A note about one stored list names its day:
    the same notes stand beside an old list."""
    from supply_demand import smc
    out = [f"Ranked by close over the previous market day's close, on stored split-adjusted daily bars. At least "
           f"${C.MIN_CLOSE:,.2f} and ${C.MIN_DOLLAR_VOL:,.0f} traded (close x volume), top {C.TOP_N}. Known OTC names are "
           "left out."]
    missing = doc["coverage"]["exchange_missing"] if doc else 0
    if missing > 0:
        out.append(f"On the {mmdd(doc['session'])} list, exchange is not on file for {missing} of the {len(doc['rows'])} ranked "
                   "names, so they may be OTC.")
    out.append("The leverage map covers single-stock funds. Other leveraged funds are flagged from a stored fund category.")
    if doc and doc["levered_map"]["state"] != "ready":
        out.append(f"The leverage map was {doc['levered_map']['state']} when the {mmdd(doc['session'])} list "
                   "was built, so leverage can be unknown.")
    atr_days = smc._atr.__defaults__[0]
    out.append("Order block: the price range of the last down day before a larger up day, a pattern in past daily bars. "
               f"Broken: a later daily close under its low. The scan covers up to {smc.SWEEP_LOOKBACK} daily bars and sizes "
               f"the up day against the last {atr_days} days, so a later day can change which ones are found. The up-day test "
               "can pass on a small gain.")
    out.append("Display only. No proven edge.")
    return out


# ── the answer ───────────────────────────────────────────────────────────────────────────────────────────────────
def _base(state: str, now: datetime, doc: Optional[dict] = None) -> dict:
    """Every key of the answer, empty. The same keys in every state."""
    return {"state": state, "title": C.TITLE, "expected_session": None, "session": None, "prev_session": None,
            "server_now": _et(now).isoformat(timespec="seconds"), "current_until": None, "last_success": None,
            "nightly_on": C.NIGHTLY_ON is True, "status_text": None, "empty_text": None, "coverage": None, "finality": None,
            "source": None, "rows": [], "groups": [], "last_good": None, "counts": None, "notes": notes(doc),
            "method_text": C.METHOD_DAILY}


def closed(state: str, now: datetime) -> dict:
    """The answer of a gate, the switch or a read fault: nothing about any list."""
    return dict(_base(state, now), status_text=CLOSED_TEXT[state])


def _payload(now: datetime, db) -> dict:
    expected = SS.last_completed(now)
    ok, doc = store.newest(db if db is not None else store.default_db(), expected)
    if not ok:
        return closed(ERROR, now)
    off = "" if C.NIGHTLY_ON is True else NIGHTLY_OFF_TEXT
    out = _base(NEVER, now, doc)
    out.update(expected_session=expected.isoformat(), current_until=SS.current_until(expected).isoformat())
    if doc is None:
        out["status_text"] = NEVER_TEXT + off
        return out
    session = doc["session"]
    if SS.day_of(session) is None or session != doc["_id"]:
        raise ValueError("a stored list without its session")
    out["last_success"] = {"session": session, "built_at": doc["built_at"]}
    body = {"session": session, "coverage": _coverage(doc), "finality": _finality(doc),
            "rows": [_row(r, session) for r in doc["rows"]], "groups": _groups(doc)}
    if session == expected.isoformat():
        out.update(body, state=READY, prev_session=doc["prev_session"], source=doc["source"], counts=doc["counts"])
        if not body["rows"]:
            out["empty_text"] = f"No stored name with a confirmed {mmdd(session)} close passed the filters."
        return out
    due = SS.due_at(expected)
    if _et(now) < due:
        out.update(state=PENDING, status_text=PENDING_TEXT.format(day=mmdd(expected), due=f"{due:%H:%M}",
                                                                  due_day=mmdd(due)) + off)
    else:
        out.update(state=STALE, status_text=STALE_TEXT.format(day=mmdd(expected)) + off)
    out["last_good"] = body
    return out


def payload(now: datetime, *, db=None) -> dict:
    """The list as the page draws it at `now`. A store that does not answer or a doc that cannot be read -> `error`."""
    try:
        return _payload(now, db)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily gainers: the list failed: %s", type(exc).__name__)
        return closed(ERROR, now)
