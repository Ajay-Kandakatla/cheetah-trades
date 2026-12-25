"""🧭 Entry feed — the candidate shape and the state vocabulary (BUILD SPEC entry-quality 2026-12-23 §4, §5 B1).

MAPPING ONLY, NO RENAMES. Each strategy keeps its own `state` word; it is served unchanged as `native_state` beside the
feed's `state` (FEED_STATES). Freshness words (`not_reread`, `stale`) are orthogonal: they live in `coverage.reason`
and never map to a state. `entered` / `closed` are lane states (Phase D) — never feed states: a feed row is a signal,
not a position.

A native word this table does not know (or a read with no `state` key) maps to `unknown` — never `watching`.

Pure: no I/O, no clock. UNMEASURED.
"""
from __future__ import annotations

import hashlib
from typing import Optional

from . import constants as EC

FEED_STATES = ("watching", "forming", "current_aplus", "previous_aplus", "stopped", "missed", "invalidated",
               "expired", "unknown", "modeled_fill")
HISTORY_KINDS = (None, "previous_aplus", "missed", "stopped", "modeled_fill")
STOP_SOURCES = ("gg_alert", "lod", "entry_candle_5m_low", "hod", "inferred_pct")
COVERAGE_REASONS = (None, "not_screened", "stale", "missing_data", "outside_budget", "capped", "not_reread",
                    "on_demand")
VEHICLE_DIRECTIONS = ("long", "short", "long_inverse_etf")
CLAIM_STATES = ("pushed", "shadow", "refused", "none")       # + "owner_5m:<state>" (merge point M2)
OWNER_5M_PREFIX = "owner_5m:"
FRAMES = ("5m", "15m", "1m")

# ── the candidate (schema 1) — every brief field, in this order ─────────────────────────────────────────────────
CANDIDATE_KEYS = ("id", "setup_day_key", "strategy", "variant", "setup", "side", "vehicle", "symbol", "session",
                  "state", "native_state", "history_kind", "trigger", "stop", "frame", "bar_close_t", "observed_t",
                  "published_t", "publish_lag_s", "fresh_until", "expiry_t", "max_entry", "max_entry_why",
                  "latest_bar", "evidence", "basis", "coverage", "invalidation", "signal_ok")
STOP_KEYS = ("px", "source", "structural", "cap_applied", "cite")
STAMP_KEYS = ("utc", "et")
MAX_ENTRY_KEYS = ("px", "rule", "cite")
BAR_KEYS = ("t", "o", "h", "l", "c", "v")
EVIDENCE_KEYS = ("key", "label", "ok", "value_text", "need_text")
BASIS_KEYS = ("collection", "doc_id", "pass_id", "cron", "read_at", "push_mode", "claim", "modeled")
CLAIM_KEYS = ("id", "state", "native")
COVERAGE_KEYS = ("pass_at", "pass_stale", "bars_through", "halts", "reason")
HALT_KEYS = ("read_ok", "read_at", "session_date")
INVALIDATION_KEYS = ("reason", "at", "detail")
SIGNAL_KEYS = ("ok", "why_not")
SERVE_KEYS = CANDIDATE_KEYS + ("age_s",)                     # the route adds `age_s` (recomputed at serve)

# ── §4: (strategy, side) → native state → feed state. Conditional words (A+ pushable or not, a Luk "listed" chase,
#    an SF "triggered" with or without its modeled entry) are resolved by `feed_state` below.
APLUS_COND = "?aplus"                                        # current_aplus when pushable, else previous_aplus
LISTED_COND = "?listed"                                      # missed when the listing reason is his chase, else invalidated
SF_TRIGGERED_COND = "?sf_triggered"                          # current_aplus (modeled) with entry_t, else forming
_LUK = {"none": "watching", "forming": "forming", "aplus": APLUS_COND, "triggered": "previous_aplus",
        "stopped": "stopped", "listed": LISTED_COND}
MAP = {
    (EC.GG, "long"): {"none": "watching", "forming": "forming", "aplus": APLUS_COND, "triggered": "previous_aplus",
                      "stopped": "stopped", "invalid": "invalidated", "partial": "invalidated"},
    (EC.LUK, "long"): dict(_LUK),
    (EC.LUK, "short"): dict(_LUK),
    (EC.SF, "long"): {"waiting": "watching", "first_push": "forming", "push_failed": "forming",
                      "triggered": SF_TRIGGERED_COND, "late": "missed", "not_held": "invalidated",
                      "split": "invalidated", "too_extended": "invalidated", "closed": "expired",
                      "held_over": "expired", "no_push": "expired", "no_facts": "unknown"},
}
HISTORY_OF = {"previous_aplus": "previous_aplus", "missed": "missed", "stopped": "stopped",
              "modeled_fill": "modeled_fill"}


def feed_state(strategy: str, side: str, native, *, pushable: bool = False, chase: bool = False,
               has_entry: bool = False) -> str:
    """The feed state of one native word (§4). Unknown (strategy, side), a non-string or an unmapped word → "unknown"."""
    table = MAP.get((strategy, side))
    if table is None or not isinstance(native, str):
        return "unknown"
    v = table.get(native)
    if v is None:
        return "unknown"
    if v == APLUS_COND:
        return "current_aplus" if pushable is True else "previous_aplus"
    if v == LISTED_COND:
        return "missed" if chase is True else "invalidated"
    if v == SF_TRIGGERED_COND:
        return "current_aplus" if has_entry is True else "forming"
    return v


def history_kind(state: str) -> Optional[str]:
    return HISTORY_OF.get(state)


def _part(x) -> str:
    return "" if x is None else str(x)


def candidate_id(strategy, variant, side, setup, symbol, session, frame, entry_bar_t) -> str:
    """"c1-" + sha256(schema|strategy|variant|side|setup|SYM|session|frame|entry_bar_t or "pending")[:24]. Same inputs →
    same id; a new entry bar → a new id (and the SAME setup_day_key)."""
    parts = [str(EC.FEED_SCHEMA), _part(strategy), _part(variant), _part(side), _part(setup),
             _part(symbol).upper(), _part(session)[:10], _part(frame), _part(entry_bar_t) or EC.ID_PENDING]
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return EC.ID_PREFIX + digest[:EC.ID_HASH_LEN]


def setup_day_key(session, symbol, strategy, side, setup) -> str:
    """"{session}|{SYM}|{strategy}|{side}|{setup}" — the once-per-day key the lane claims (§5 C1/D2)."""
    return f"{_part(session)[:10]}|{_part(symbol).upper()}|{_part(strategy)}|{_part(side)}|{_part(setup)}"


def ordered(c: dict, keys=CANDIDATE_KEYS) -> dict:
    """`c` cut to `keys`, in that order; a missing key → None (never a guessed value)."""
    return {k: c.get(k) for k in keys}


def is_candidate(c) -> bool:
    return isinstance(c, dict) and all(k in c for k in CANDIDATE_KEYS)


__all__ = ["FEED_STATES", "HISTORY_KINDS", "STOP_SOURCES", "COVERAGE_REASONS", "VEHICLE_DIRECTIONS", "CLAIM_STATES",
           "CANDIDATE_KEYS", "SERVE_KEYS", "MAP", "feed_state", "history_kind", "candidate_id", "setup_day_key",
           "ordered", "is_candidate"]
