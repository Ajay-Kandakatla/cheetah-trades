"""Common Watch: what a row may be called on THIS request's clock (spec 1.4, decisions D2-D4, 2026-12-26). Pure, no I/O.

Ajay via Dot, 2026-12-26: "Never promote prior-session triggered/stopped cards, 9/21 proximity, missing/unknown data or
unverified ETF/cash gates into confirmed A+." The adapter judges its own source; this module can only take a word away,
never add one."""
import math
from datetime import datetime
from typing import Optional

from . import constants as CC
from . import schema as SC

APLUS_NATIVE = "aplus"                         # the source's own stored word (chart_maps.gajjala / luk reads)
APLUS_WORD = "A+"
APLUS_SPOKEN = "signal"                        # stands in for the word inside a row that is not confirmed
PASSED_LABEL = "missed: the window passed"     # the page prints the same words (contract 2.4)
NOT_LIVE_LABEL = SC.SLOT_REASONS["session_closed"]
STALE_LABEL = SC.SLOT_REASONS["stale"]
NOT_CONFIRMED_LABEL = "not confirmed"
PENDING_DEALS = ("pending_target", "completed")
DEAL_BLOCKS_UNCHECKED = (CC.LUK, CC.MINERVINI)  # held overnight: a dated review is needed (spec 1.11)


def aware(ts) -> Optional[datetime]:
    """An ISO string or datetime WITH a zone; None for anything else (a naive stamp proves nothing)."""
    if isinstance(ts, str):
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None
    return ts if isinstance(ts, datetime) and ts.tzinfo is not None else None


def finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def levels_ok(row) -> bool:
    """Trigger and stop both present and the stop on the losing side of the trigger."""
    t, s = row.get("trigger"), row.get("stop")
    if not (finite(t) and finite(s)):
        return False
    return s > t if row.get("side") == "short" else s < t


def deal_pending(row) -> bool:
    return (row.get("deal") or {}).get("status") in PENDING_DEALS


def _down(row: dict, state: str, label: str, fold: Optional[str], why: Optional[str] = None) -> dict:
    out = {**row, "state": state, "state_label": label, "fold": fold, "is_top": False}
    if why:
        out["why_not"] = [why] + [w for w in (row.get("why_not") or ()) if w != why]
    return out


def state_now(row: dict, now: datetime) -> dict:
    """A confirmed or armed row whose `fresh_until` is behind `now` is missed. A confirmed row with no readable clock
    fails closed; an armed row with none stays (swing). Equal is still fresh. Same rule in lib/commonWatch.ts."""
    if row.get("state") not in ("confirmed", "armed"):
        return row
    raw = row.get("fresh_until")
    until = aware(raw)
    if until is None:
        passed = row["state"] == "confirmed" or raw is not None
    else:
        passed = until < now
    return _down(row, "missed", PASSED_LABEL, "stale") if passed else row


def day_live(source: str, judged: dict, now: datetime) -> bool:
    """The day source says it is live, inside its own window, for the session that is running now. The calendar has the
    last word: `tab.session_for` (market day, first to last pass time) is the widest day window any source here has."""
    from chart_maps.gajjala.tab import session_for
    session, is_today, in_window = session_for(now)
    return (CC.PLAYBOOK[source] == "day" and judged["status"] == "live" and judged["session_live"] is True
            and is_today and in_window and judged["trade_date"] == session.isoformat())


def not_confirmed(source: str, row: dict, live: bool) -> Optional[str]:
    """Why a row that says confirmed may NOT be served so; None = it may (decision D3)."""
    if "confirmed" not in CC.SLOT_STATES.get(source, ()):
        return "this list never confirms an entry"
    if not live:
        return "not a read of a session that is open now"
    if row.get("side") not in CC.SLOT_SIDES.get(source, ("long",)):
        return "list only on this side"
    if row.get("native_state") != APLUS_NATIVE:
        return "the source does not say so now"
    if row.get("fold") is not None:
        return "folded by its own source"
    if not levels_ok(row):
        return "trigger or stop missing or on the wrong side"
    if row.get("unknown"):
        return "an input could not be read"
    if row.get("block"):
        return "blocked"
    if deal_pending(row):
        return "a deal is pending or done"
    return None


def guard(source: str, row: dict, judged: dict, now: datetime) -> dict:
    """The last lock before a row is served, whatever the adapter said."""
    day = CC.PLAYBOOK[source] == "day"
    live = day_live(source, judged, now) if day else False
    if row["state"] == "confirmed":
        why = not_confirmed(source, row, live)
        if why:
            row = _down(row, "missed", NOT_CONFIRMED_LABEL, row.get("fold") or "stale", why)
    if day and not live and row["fold"] is None:           # D4: an old session is never in the open list
        row = _down(row, "missed", STALE_LABEL if judged["status"] == "stale" else NOT_LIVE_LABEL, "stale")
    return row if row["state"] == "confirmed" else unmarked(row)


def _plain(x):
    if isinstance(x, str):
        return x.replace(APLUS_WORD, APLUS_SPOKEN)
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def unmarked(row: dict) -> dict:
    """A row that is not confirmed (or is history) carries the A+ word nowhere."""
    out = _plain(row)
    if APLUS_WORD in str(row.get("state_label") or ""):
        out["state_label"] = row.get("state") or "session ended"
    return out


def qualifies(source: str, row: dict, status: str) -> tuple:
    """(True, None) or (False, SLOT_REASONS key). The deal is asked last, so `needs_deal_check` means everything else
    passes."""
    states = CC.SLOT_STATES.get(source)
    if not states:
        return False, "list_only"
    day = CC.PLAYBOOK[source] == "day"
    none = "no_aplus" if day else "nothing_armed"
    if status != ("live" if day else "last_session"):
        return False, status if status in ("not_running", "error", "building", "no_data", "stale") else "session_closed"
    if row.get("block") == "market":
        return False, "market_correction"
    if (row.get("state") not in states or row.get("side") not in CC.SLOT_SIDES.get(source, ("long",))
            or row.get("fold") is not None or not levels_ok(row) or row.get("unknown") or row.get("block")
            or deal_pending(row)):
        return False, none
    if source in DEAL_BLOCKS_UNCHECKED and (row.get("deal") or {}).get("status") != "clear_reviewed":
        return False, "needs_deal_check"
    return True, None
