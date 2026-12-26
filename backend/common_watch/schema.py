"""Common Watch: the row and the source answer. Plain dicts, pure, no I/O."""
from typing import Any, Dict

STATES = ("confirmed", "armed", "observed", "watching", "missed", "invalidated")       # also the order rank
STATUSES = ("live", "last_session", "stale", "no_data", "building", "not_running", "error")
FOLDS = (("market_blocked", "Ready, only the market blocks"), ("needs_deal_check", "Needs a deal check"),
         ("deal", "Deal"), ("failed", "Failed"), ("extended", "Extended"), ("wide_risk", "Wide risk"),
         ("stale", "Stale"), ("forming", "Forming"))
FOLD_KEYS = tuple(k for k, _t in FOLDS)
SLOT_REASONS = {"list_only": "list only", "not_running": "list not running", "no_data": "no data",
                "building": "still building", "error": "could not be read", "stale": "read is stale",
                "session_closed": "session closed", "market_correction": "market in correction",
                "market_unknown": "market state unknown", "needs_deal_check": "{n} needs a deal check",
                "no_aplus": "no A+ now", "nothing_armed": "nothing armed"}
BLOCKED_LABEL = f"blocked: {SLOT_REASONS['market_correction']}"
FORMING_LABEL, WATCHING_LABEL = "forming", "watching"
DEAL_NONE = {"status": "not_checked", "text": "deal not checked", "checked_on": None}
ROW_DEFAULTS: Dict[str, Any] = {
    "setup_key": None, "strategy": None, "side": "long", "setup": None, "setup_words": None, "symbol": None,
    "playbook": None, "hold": None, "state": None, "state_label": None, "native_state": None, "fold": None,
    "trigger": None, "trigger_word": "trigger", "stop": None, "stop_word": "stop", "risk_pct": None, "zone": None,
    "exit_text": None, "plan_note": None, "evidence": (), "met": None, "checks": None, "missing": (), "why_not": (),
    "unknown": (), "block": None, "deal": None, "as_of": None, "fresh_until": None, "also_setups": (), "also": (),
    "is_top": False, "chart": None}
BLOCK_CODES = (None, "market", "split")     # row["block"]: any value but None keeps the row out of the top slot
FOLD_ROW_KEYS = ("symbol", "side", "setup_words", "state", "state_label", "trigger", "trigger_word", "stop", "why_not",
                 "as_of", "chart")
HISTORY_ROW_KEYS = ("symbol", "side", "setup_words", "state_label", "trigger", "stop", "at")
JUDGED_DEFAULTS: Dict[str, Any] = {
    "status": None, "status_text": None, "session_live": False, "trade_date": None, "read_at": None,
    "coverage": None, "rows": (), "history": None, "slot_block": None, "empty_text": None, "notes": ()}
# session_live: a day source inside its own window. slot_block: a SLOT_REASONS key that empties the slot whatever the rows
# say (e.g. "market_unknown"). history: {"trade_date": iso, "rows": [HISTORY_ROW_KEYS dicts], "total": n} or None.


class StillBuilding(Exception):
    """The source's own memo is warming. str(exc) = the words to show."""


class SourceUnreadable(Exception):
    """A read failed. Never an empty list."""


def _fill(defaults: dict, kw: dict) -> dict:
    bad = sorted(set(kw) - set(defaults))
    if bad:
        raise KeyError(f"unknown keys {bad}")
    out = {**defaults, **kw}
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in out.items()}


def row(**kw) -> dict:
    out = _fill(ROW_DEFAULTS, kw)
    if out["state"] not in STATES or out["fold"] not in (None,) + FOLD_KEYS:
        raise ValueError(f"bad state/fold {out['state']!r}/{out['fold']!r}")
    out["deal"] = out["deal"] or dict(DEAL_NONE)
    return out


def judged(**kw) -> dict:
    out = _fill(JUDGED_DEFAULTS, kw)
    if out["status"] not in STATUSES:
        raise ValueError(f"bad status {out['status']!r}")
    out["coverage"] = out["coverage"] or {"n": None, "of": None, "text": "not read"}
    return out


def chart(kind: str, url: str, frame: str, frame_label: str, **params) -> dict:
    return {"kind": kind, "url": url, "frame": frame, "frame_label": frame_label, "params": params}
