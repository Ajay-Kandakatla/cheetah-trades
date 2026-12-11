"""🏷 GG tape + premarket tags (spec tapetags, 2026-12-10). INFO ONLY — never a filter, sort, gate, push, alert, lane
or Auto-Pilot input (tests/test_gg_tags_guards_2026_12_10.py). Every number is reused by name; a MINE line is a
Cheetah default awaiting his word (spec §7). Tape tags are read ON TAP for one name (on_tap.py); the cron child computes
🅿️ only (spec tapetap, 2026-12-10)."""
from __future__ import annotations

import sys

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from orderflow import retail as RT
from orderflow import tape_burst_kinds as TBK
from orderflow import tape_control as TC
from short_interest import read as SIR

COLL = "gajjala_tape_tags"                # MINE — one doc per (session, symbol): the 🅿️ block (no tape state — tape is on tap)
COLL_STATE = "gajjala_tape_tags_state"    # MINE — the lease doc + the pass doc
PASS_DOC_ID = "latest"
ARGV_CHILD = [sys.executable, "-m", "chart_maps.gg_tags.runner", "--child"]   # FIXED argv (ops/docker_watchdog.py)
ENV_SWITCH = "GG_TAPE_TAGS"               # "off" → nothing spawned, the endpoint answers state "off"; else on.
                                          # backend/tests/conftest.py ASSIGNS "off" for the whole test session
                                          # (the LUK_ENABLED pattern); a test that needs it on sets it itself.

CADENCE_SEC = GC.PASS_CADENCE_SEC         # reuse — one 🅿️ child per 🚩 cron pass; the served ttl_sec
MAX_NAMES = TBK.CHARTMAPS_MAX_SYMBOLS     # his "cap 150" (2026-10-14), reused for the 🅿️ pass · HIS CALL 3
MAX_429 = TC.MAX_429                      # the on-tap read's 429 cap per window
TTL_DAYS = GC.READS_TTL_DAYS
STALE_SEC = WC.RUNNERS_STALE_SEC          # MINE (reuse) — an on-tap read older than this shows its age, live window only · HIS CALL 4
MIN_PRINTS = RT.MIN_TRADES_FOR_READ       # MINE (reuse) — fewer flow prints → no tape tags, with the reason · HIS CALL 5
RETAIL_MIN_PRICE = 1.00                   # MINE — Reg NMS Rule 612: under $1.00 a sub-penny price is an ordinary quote · HIS CALL 8
MAX_SYMBOLS = SIR.MAP_MAX_SYMBOLS         # the endpoint's cut; the FE chunk must equal it
RULE = TC.RULE_WORD                       # "tick rule" · HIS CALL 1
RULE_NOTE = TC.RULE_NOTE

KEYS = ("pm", "buyers", "bursts", "blocks", "dark", "retail")     # the served order · HIS CALL 10
VISIBLE = ("pm",)                         # the ONE chip outside the fold — his pick 2026-12-10: "🅿️ now, tape on tap"
TAPE_KEYS = KEYS[1:]
GLYPH = {"pm": "🅿️", "buyers": "⚖️", "bursts": "⚡", "blocks": "🧱", "dark": "🌑", "retail": "🛒"}
NAME = {"pm": "Premarket volume vs float", "buyers": "Buyers vs sellers", "bursts": "Bursts",
        "blocks": "Block prints", "dark": "Off-exchange share", "retail": "Retail prints"}

TESTING = frozenset(TAPE_KEYS)            # THE flag. A key here prints TESTING_TEXT in its ⓘ. Take a key out ONLY
                                          # when its verdict is in MEASURED_TAPE (the guard test fails otherwise).
TESTING_TEXT = "🧪 being tested"
STUDY_ID = "wf_b4077748-d51"
STUDY_FEATURES = {                        # tag → the frozen study's feature ids (scratchpad/tapewin/design.md §3.1)
    "buyers": ("buy_share_D", "buy_share_H", "cum_delta_float_D"),
    "bursts": ("buy_burst_any_D", "sell_burst_any_D"),
    "blocks": ("ge10k_share_D", "big_print_any_D", "block_buy_tilt_D"),
    "dark": ("trf_share_D", "trf_share_H"),
    "retail": ("retail_share_D", "retail_imb_D"),
}
STUDY_OUTCOMES = ("win15", "r_net", "dip")
MEASURED_TAPE = "scripts/tape_winners_measured.json"       # the frozen study's artefact; NOT on this branch yet
MEASURED_PM = "scripts/pm_rotation_quick_measured.json"    # be-pm writes it (relative to backend/)
