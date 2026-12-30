"""Every number the setup watch uses (spec §3.1, 2026-12-30). The strategy numbers stay in the two engines' own constant
files: this file imports, never retypes, and edits neither.

Provenance tag that STARTS the comment of every assignment:
  HIS CALL Qn  = a choice Ajay has not made yet; the value shipped is the one that sends nothing
  derived      = read from chart_maps.gajjala.constants (GC) or chart_maps.luk.constants (LC)
  MEASURED     = the planner's read-only probe or the dated study; served as words, never applied
  MINE         = a storage key, a state name or the route's own wiring
"""
from __future__ import annotations

import math

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC

# ── the switch ───────────────────────────────────────────────────────────────────────────────────────────────────
MODES = ("off", "shadow", "notify")          # MINE — off: nothing at all; shadow: record only; notify: may send CHANNELS
LUK_ORH_NOTIFY_MODE = "shadow"               # HIS CALL Q1 — Ajay 2026-12-30 07:47 CT: "AFTER-CLOSE ORH SHADOW ONLY …
# LUK_ORH_NOTIFY_MODE="shadow" only, no pushes, no extra provider traffic". Its own switch: LC.LUK_PUSH_MODE is never read
# as permission, and "notify" needs a new word from him.
FRESH_LIMIT_SEC = None                       # HIS CALL Q2 — the age limit of a send in seconds; None = nothing is ever sent
REQUIRE_DAILY = True                         # HIS CALL Q8 — an A+ on a name with no daily bars on file is not sent
HOLD_GAJJALA_FIRST_15 = True                 # HIS CALL Q14 — a name on both boards is held in Gajjala's first 15 minutes
COOLDOWN_SEC = None                          # HIS CALL Q6 — None = one send per name per session

# ── what is recorded, what may be sent ───────────────────────────────────────────────────────────────────────────
ORH_SETUP, MEM_SETUP, COLL = "opening_range_high", "list", "setup_watch_events"   # MINE — the setup keys, the collection
CONFIRMED = "ORH:confirmed_aplus"            # MINE — family:state of the one state with a channel
NOTIFY_STATES = (CONFIRMED,)                 # MINE — the states a send may be chosen for
CHANNELS = {CONFIRMED: LC.LUK_KIND}          # derived — event → push kind; potentials and new names have none (Q5)
BOARDS = ("luk", "gajjala")                  # HIS CALL Q11 — the boards read
FEEDS = {"luk": ("luk_setups", "luk_list"),  # MINE — each feed keeps its own baseline
         "gajjala": ("gg_list", "gg_potentials")}

# ── clocks and sizes ─────────────────────────────────────────────────────────────────────────────────────────────
CONTINUITY_SEC = GC.PASS_CADENCE_SEC + GC.LEASE_SEC   # derived — one step plus the lease (gajjala.potential's own rule)
TTL_DAYS = GC.LEDGER_TTL_DAYS                # derived — kept as long as the pass records
ROWS_SHOWN = GC.TILE_LIMIT_DEFAULT           # derived — rows per group until "all" is asked
REFRESH_SEC = LC.LUK_NEXT_READ_SEC           # derived — the tab's re-ask while the list is open

# ── served facts, never applied ──────────────────────────────────────────────────────────────────────────────────
LATENCY = {"from": "25 Nov", "to": "29 Dec", "1m": (253, 248), "5m": (76, 79)}   # MEASURED — (median seconds, n) per candle
STUDY = {"from": "16 Nov", "to": "11 Dec", "sessions": 19, "n": 271, "mean_pct": -0.15}   # MEASURED — a trade, on average


def mode() -> str:
    """The switch, read at call time: LUK_ORH_NOTIFY_MODE when it is one of MODES, anything else → "off"."""
    return LUK_ORH_NOTIFY_MODE if LUK_ORH_NOTIFY_MODE in MODES else MODES[0]


def _positive(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def problems() -> list:
    """What is wrong with the settings, in words. Any entry → events are still recorded, nothing is sendable."""
    out = [f"{s} has no phone channel" for s in NOTIFY_STATES if not CHANNELS.get(s)]
    if FRESH_LIMIT_SEC is not None and not _positive(FRESH_LIMIT_SEC):
        out.append("the age limit is not a number above 0")
    if COOLDOWN_SEC is not None and not _positive(COOLDOWN_SEC):
        out.append("the cooldown is not a number above 0")
    out += [f"unknown board {b}" for b in BOARDS if b not in FEEDS]
    return out
