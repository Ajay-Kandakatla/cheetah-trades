"""Switches and names of the relative-volume observations. The volume multiple and the average's length are NOT here:
they are chart_maps.bnf_dip's own, read through engine.spike_mult() / engine.vol_n() at call time."""
from __future__ import annotations

MODES = ("off", "shadow")
MODE = "off"                       # HIS CALL 2: the observation log. "off" = zero writes, the log is never imported
ACCEL_DELTA_MIN = None             # HIS CALL 3. None = acceleration is off
COOLDOWN_SESSIONS = None           # HIS CALL 5. None = one observation per name, kind and close
COLL, VERSION, KEY_PREFIX = "rvol_obs_events", 1, "RV"
BOARDS = ("bnf_dip", "oversold", "growth")
KINDS = ("cross", "accel")
CONTEXTS = ("up_high", "down_high", "down_low", "up_low", "mixed")     # also the display order

_BNF_TAG = "bnf"


def mode() -> str:
    """MODE when it is a known one, else "off". Read at call time."""
    return MODE if MODE in MODES else "off"


def tag(board: str, section) -> str:
    """"bnf:signal" | "bnf:watch" | "bnf:recovered" | "oversold" | "growth"."""
    return f"{_BNF_TAG}:{section}" if board == "bnf_dip" else str(board)


def board_of(tag_: str) -> str:
    """"bnf:watch" -> "bnf_dip"."""
    head = str(tag_).split(":", 1)[0]
    return "bnf_dip" if head == _BNF_TAG else head
