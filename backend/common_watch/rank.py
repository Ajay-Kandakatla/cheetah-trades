"""Common Watch: order and the one top pick (spec 1.5, decisions D2 and D5, 2026-12-26). Pure. Order is ours, not
measured: the row's state first, then the source tab's own order. No score, no weight, never a forced pick."""
from typing import Optional

from . import constants as CC
from . import schema as SC
from . import states as ST

NOT_FIRST = "one pick per strategy, another comes first"


def order(rows) -> list:
    """Stable: SC.STATES index, then the order the adapter gave."""
    return sorted(rows, key=lambda r: SC.STATES.index(r["state"]))


def pick(source: str, rows, status: str) -> Optional[dict]:
    """The first row, in served order, that passes every condition; None is a normal answer."""
    return next((r for r in order(rows) if ST.qualifies(source, r, status)[0]), None)


def _empty_code(source: str, judged: dict, rows) -> str:
    status = judged["status"]
    if source not in CC.SLOT_STATES:
        return "list_only"
    if status in ("not_running", "error", "building", "no_data", "stale"):
        return status
    day = CC.PLAYBOOK[source] == "day"
    if day and status != "live":
        return "session_closed"
    if any(r["fold"] == "market_blocked" for r in rows):
        return "market_correction"
    if judged["slot_block"]:
        return judged["slot_block"]
    if deal_n(source, rows, status):
        return "needs_deal_check"
    return "no_aplus" if day else "nothing_armed"


def deal_n(source: str, rows, status: str) -> int:
    """Rows that miss the slot only because nobody has checked them for a deal."""
    return sum(1 for r in rows if r["fold"] == "needs_deal_check"
               or ST.qualifies(source, r, status)[1] == "needs_deal_check")


def why_not_top(source: str, row: dict, judged: dict) -> list:
    """Words for a shown card that is not the top pick and whose adapter gave none: the page never leaves it unsaid."""
    ok, code = ST.qualifies(source, row, judged["status"])
    if row["unknown"]:
        return list(row["unknown"])
    if judged["slot_block"]:
        code = judged["slot_block"]
    elif ok:
        return [NOT_FIRST]
    if code == "needs_deal_check":
        return [row["deal"]["text"]]
    return [SC.SLOT_REASONS[code]]


def slot(source: str, judged: dict, rows, picked: Optional[dict]) -> dict:
    """The `top` block. An empty slot always says why."""
    out = {"can_hold": source in CC.SLOT_STATES, "symbol": None, "setup_key": None, "reason_code": None, "reason": None}
    if picked is not None:
        return {**out, "symbol": picked["symbol"], "setup_key": picked["setup_key"]}
    code = _empty_code(source, judged, rows)
    return {**out, "reason_code": code,
            "reason": SC.SLOT_REASONS[code].format(n=deal_n(source, rows, judged["status"]))}
