"""Other A+ systems on the 🅰️ Past A+ page — the neutral registry and the ONE shape normaliser (2026-12-14, SPEC lukaplus
rev 2 §3.0, §3.2, WP be-page).

Ajay 2026-12-14, verbatim: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor
and also can you pull A+ from Luks also please" · "Add Luks".

This module sits OUTSIDE both packages on purpose: Gajjala's package (`chart_maps/gajjala/`) never names another system,
and the other system's package never reaches into Gajjala's page. The page reaches this module lazily through its seam
(`past_aplus._others_default`); this module reaches each adapter lazily through `ADAPTERS`.

`read(win)` → one frozen-shape dict per registered system (READ_KEYS + "dropped"), registry order. It NEVER raises: a dead
adapter (an import fault, a raise, an answer that is not a source read) answers `down(...)` — a "fault" entry with its own
fault line — never nothing and never an empty "ok".

`shape(entry)` is the trust boundary [C2]: every field of every ring is type-checked by `ring_shape`; an unknown key is
dropped; a ring with no listable date is refused and counted in `dropped`; `shape(shape(x)) == shape(x)`, so the
registry shapes once and the page shapes again and the count survives. Display only: no alert, push, gate, lane, order
or Watch seat reads this. Mongo reads only (inside the adapters). UNMEASURED.
"""
from __future__ import annotations

import importlib
import logging
import math
from datetime import date
from typing import Optional

log = logging.getLogger("chart_maps.aplus_sources")

# (module, key, tag, name) — APPEND only. The adapter's own KEY / TAG / NAME must equal its row (pinned by the joint test).
ADAPTERS = (("chart_maps.luk.aplus_rows", "luk", "🥇", "Luk"),)

# ── the frozen contract (§3.0) — typed identically in every adapter; a test pins equality ─────────────────────────
READ_KEYS = ("key", "tag", "name", "state", "fault_text", "empty_text", "tag_title", "rule_text", "best_span", "names")
STATES = ("ok", "fault")
RING_KEYS = ("id", "date", "at_et", "setup", "setup_label", "trigger", "line", "rang_text", "state", "graded",
             "result", "detail", "best_pct", "best_r", "sessions")
TEXT_KEYS = ("fault_text", "empty_text", "tag_title", "rule_text", "best_span")
DROPPED = "dropped"

# ── words (MINE) ──────────────────────────────────────────────────────────────────────────────────────────────────
FAULT_TEXT = "{tag} {name}'s A+ could not be read this time — the 🚩 Gajjala names, dates and order are right."
EMPTY_TEXT = "No {tag} {name} A+ recorded in these sessions."
RESULT_UNREADABLE = "result not readable"         # a dated ring whose result is not a served word

_RING_STR_OR_EMPTY = ("detail", "setup_label", "rang_text")
_RING_STR_OR_NONE = ("id", "at_et", "setup", "line", "state")
_RING_NUM = ("trigger", "best_pct", "best_r")


def _fin(x) -> Optional[float]:
    """Finite number, never a bool (the page's own rule)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


def _nonempty(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _iso(x) -> Optional[str]:
    if not isinstance(x, str):
        return None
    try:
        return date.fromisoformat(x[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def _count(x) -> int:
    return x if isinstance(x, int) and not isinstance(x, bool) and x >= 0 else 0


def ring_shape(r) -> Optional[dict]:
    """One ring → exactly RING_KEYS with every type of §3.0 enforced; None = not listable (not a dict / no ISO date)."""
    if not isinstance(r, dict):
        return None
    d = _iso(r.get("date"))
    if d is None:
        return None
    out = {}
    for k in RING_KEYS:
        v = r.get(k)
        if k == "date":
            out[k] = d
        elif k in _RING_STR_OR_EMPTY:
            out[k] = v if isinstance(v, str) else ""
        elif k in _RING_STR_OR_NONE:
            out[k] = v if isinstance(v, str) else None
        elif k in _RING_NUM:
            out[k] = _fin(v)
        elif k == "sessions":
            out[k] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        elif k == "graded":
            out[k] = v is True
        elif k == "result":
            out[k] = v if _nonempty(v) else None
    if out["result"] is None:
        out["result"] = RESULT_UNREADABLE
        out["graded"] = False
        out["best_pct"] = None
    return out


def _ring_newest(r: dict) -> tuple:
    return (r["date"], r["at_et"] or "")


def down(key, tag, name) -> dict:
    """A shaped read in state "fault" — its own fault line, no names."""
    out = {k: "" for k in READ_KEYS}
    out.update(key=key, tag=tag, name=name, state=STATES[1], fault_text=FAULT_TEXT.format(tag=tag, name=name),
               names={}, **{DROPPED: 0})
    return out


def shape(entry) -> Optional[dict]:
    """One adapter answer → READ_KEYS + "dropped", or None (not a source read). NEVER raises. Idempotent."""
    try:
        if not isinstance(entry, dict):
            return None
        key, tag, name, state = entry.get("key"), entry.get("tag"), entry.get("name"), entry.get("state")
        if not (_nonempty(key) and _nonempty(tag) and _nonempty(name)) or state not in STATES:
            return None
        out = {"key": key, "tag": tag, "name": name, "state": state}
        for k in TEXT_KEYS:
            v = entry.get(k)
            out[k] = v if isinstance(v, str) else ""
        dropped = _count(entry.get(DROPPED))
        names = entry.get("names")
        if state == STATES[0] and not isinstance(names, dict):
            state = out["state"] = STATES[1]
        if state == STATES[1]:
            if not out["fault_text"].strip():
                out["fault_text"] = FAULT_TEXT.format(tag=tag, name=name)
            out["names"] = {}
            out[DROPPED] = dropped
            return out
        by: dict = {}
        for sym, rings in names.items():
            if not _nonempty(sym) or not isinstance(rings, list):
                dropped += 1
                continue
            s = sym.strip().upper()
            for r in rings:
                got = ring_shape(r)
                if got is None:
                    dropped += 1
                else:
                    by.setdefault(s, []).append(got)
        out["names"] = {s: sorted(v, key=_ring_newest, reverse=True) for s, v in by.items() if v}
        out[DROPPED] = dropped
        return out
    except Exception as exc:                                        # noqa: BLE001 — the trust boundary never raises
        log.warning("aplus sources: shape failed: %s", type(exc).__name__)
        return None


def clean(got, key, tag, name) -> Optional[dict]:
    """`shape` + the registry's own key / tag / name (an adapter answering for another system is refused)."""
    s = shape(got)
    if s is None or (s["key"], s["tag"], s["name"]) != (key, tag, name):
        return None
    return s


def read(win, *, adapters=None) -> list:
    """One shaped read per registered adapter, registry order. NEVER raises; a dead adapter → `down(...)`."""
    out = []
    try:
        reg = list(ADAPTERS if adapters is None else adapters)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("aplus sources: registry unreadable: %s", type(exc).__name__)
        return out
    try:
        days = list(win or [])
    except Exception:                                               # noqa: BLE001
        days = []
    for item in reg:
        try:
            mod, key, tag, name = item
        except Exception:                                           # noqa: BLE001
            log.warning("aplus sources: a registry row is not (module, key, tag, name)")
            continue
        try:
            got = clean(importlib.import_module(mod).read(list(days)), key, tag, name)
        except Exception as exc:                                    # noqa: BLE001 — one dead adapter never blanks a page
            log.warning("aplus sources: %s read failed: %s", key, type(exc).__name__)
            got = None
        out.append(got if got is not None else down(key, tag, name))
    return out


__all__ = ["ADAPTERS", "READ_KEYS", "STATES", "RING_KEYS", "TEXT_KEYS", "DROPPED", "FAULT_TEXT", "EMPTY_TEXT",
           "RESULT_UNREADABLE", "ring_shape", "shape", "down", "clean", "read"]
