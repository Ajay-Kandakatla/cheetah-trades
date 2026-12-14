"""🎓 Stock Fessor — THE ONE tag engine every A+ surface reads (SPEC stockfessor rev 5 §3.7, WP-5 sf-served, 2026-12-13).

Ajay 2026-12-13: "tag the card with Stockfessor or something in A+" · HIS 2026-12-13 Q9: "Everywhere" (🅰️ cards + rows, A+
cards on 🚩 subs, 👀 Watch A+ seats, 📋 all-strategies A+ rows, 🏁 track-record A+ rows).

ONE read (`store.qualifying` over the pass's day docs, injected as `read=`), ONE word source (`words.tag_words`). A row
gains `sf_text` / `sf_title` ONLY when its (session, SYM) day doc `qualifies`; every other row keeps every byte.
Plan-then-apply: the plan never mutates, every assignment is computed FIRST, then all are assigned — a fault anywhere
assigns nothing. Never raises, never reorders, drops, caps, gates, seats or pushes. Label only. UNMEASURED.
The owner-only rule (SFR.SF_TAG_OWNER_ONLY) is the CALL SITE's (tab.py / payload.py, WP-4): this module never sees a viewer.
"""
from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger("chart_maps.stockfessor.tagging")

TAG_KEYS = ("sf_text", "sf_title")


# ── small guards ───────────────────────────────────────────────────────────────────────────────────────────────
def _sym(r) -> Optional[str]:
    s = r.get("symbol") if isinstance(r, dict) else None
    return s.strip().upper() if isinstance(s, str) and s.strip() else None


def _iso(x) -> Optional[str]:
    return x if isinstance(x, str) and x.strip() else None


def _rows(x) -> list:
    """Dict rows of a list — anything else (None, a dict, a str) → no rows."""
    return [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []


def _d(x) -> dict:
    return x if isinstance(x, dict) else {}


def _default_read(pairs):
    """THE read behind every 🎓 tag — lazy, so nothing touches the store at import."""
    from chart_maps.stockfessor import store
    return store.qualifying(pairs)


# ── the map ────────────────────────────────────────────────────────────────────────────────────────────────────
def tag_map(pairs, *, read=None) -> Optional[dict]:
    """{(session_iso, SYM): words.tag_words(doc)} for the docs that qualify. No pairs → {} and NO read. A fault (the
    reader answers None / not a dict, or anything raises) → None."""
    try:
        keys = []
        for k in pairs or ():
            if (isinstance(k, tuple) and len(k) == 2 and _iso(k[0]) and _iso(k[1]) and k not in keys):
                keys.append((k[0], k[1].upper()))
        keys = list(dict.fromkeys(keys))
        if not keys:
            return {}
        docs = (read or _default_read)(keys)
        if not isinstance(docs, dict):
            return None
        from chart_maps.stockfessor import words as W
        out = {}
        for k in keys:
            doc = docs.get(k)
            if isinstance(doc, dict) and doc.get("qualifies") is True:
                tw = W.tag_words(doc)
                if isinstance(tw, dict) and _iso(tw.get(TAG_KEYS[0])):
                    out[k] = {key: tw.get(key) for key in TAG_KEYS}
        return out
    except Exception as exc:                                        # noqa: BLE001 — a tag never takes a page down
        log.warning("stockfessor tags: read failed: %s", type(exc).__name__)
        return None


# ── the plans (never mutate, never raise) ──────────────────────────────────────────────────────────────────────
def _add(plan: list, seen: set, row: dict, day) -> None:
    sym, iso = _sym(row), _iso(day)
    if sym is None or iso is None or id(row) in seen:
        return
    seen.add(id(row))
    plan.append((row, (iso, sym)))


def plan_board(out: dict, session_iso: str, sub_k: str) -> list:
    """[(row, (session_iso | row["date"], SYM))] over the A+ rows of one GG board payload (SFR.SF_TAG_SURFACES). A
    shape that is not the expected list / dict plans nothing there; any fault → []."""
    try:
        from chart_maps.gajjala import all_table as AT
        from chart_maps.gajjala import constants as GC
        from chart_maps.gajjala import detectors as DT
        from chart_maps.gajjala import ledger as GL
        if not isinstance(out, dict):
            return []
        plan, seen = [], set()
        every = sub_k == GC.PAST_APLUS_SUB
        for t in _rows(out.get("tiles")):                                   # sub_aplus_cards / past_aplus_cards
            if every or _d(t.get("gajjala")).get("state") in DT.STATES[:2]:
                _add(plan, seen, t, session_iso)
        for r in _rows(_d(out.get("past_aplus")).get("quiet")):              # past_aplus_rows
            _add(plan, seen, r, session_iso)
        for r in _rows(_d(out.get("table")).get("rows")):                    # all_strategies_aplus_rows
            if r.get("tier_key") == AT.TIERS[0]:
                _add(plan, seen, r, session_iso)
        tr = _d(out.get("track_record"))                                     # track_record_aplus_rows — the ROW's date
        for days in (tr.get("days"), _d(tr.get("aplus")).get("days")):
            for d in _rows(days):
                for r in _rows(d.get("rows")):
                    if r.get("kind") == GL.KINDS[1]:
                        _add(plan, seen, r, r.get("date"))
        return plan
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor tags: board plan failed: %s", type(exc).__name__)
        return []


def plan_watch(rows: list, session_iso: str) -> list:
    """[(row, (session_iso, SYM))] over the 👀 Watch rows that are A+: a dict `aplus` block, or a 🤖 seat whose `why`
    is WC.AUTO_APLUS_WHY. Any fault → []."""
    try:
        from chart_maps.gajjala_watch import constants as WC
        plan, seen = [], set()
        for r in _rows(rows):                                              # watch_aplus_rows
            if isinstance(r.get("aplus"), dict) or _d(r.get("auto")).get("why") == WC.AUTO_APLUS_WHY:
                _add(plan, seen, r, session_iso)
        return plan
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor tags: watch plan failed: %s", type(exc).__name__)
        return []


# ── apply ──────────────────────────────────────────────────────────────────────────────────────────────────────
def apply(plan, tags) -> int:
    """Sets TAG_KEYS on every planned row whose key is in `tags`. Every assignment is computed FIRST, then all are
    assigned — never half-applied. `tags` not a dict, a bad plan, or any fault → 0 and nothing touched."""
    if not isinstance(tags, dict) or not isinstance(plan, list):
        return 0
    try:
        todo = []
        for item in plan:
            if not (isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], dict)):
                continue
            row, key = item
            tw = tags.get(key)
            if isinstance(tw, dict) and _iso(tw.get(TAG_KEYS[0])):
                todo.append((row, {k: tw.get(k) for k in TAG_KEYS}))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor tags: apply failed: %s", type(exc).__name__)
        return 0
    for row, vals in todo:
        row.update(vals)
    return len(todo)


def tag_board(out: dict, session_iso: str, sub_k: str, *, read=None) -> int:
    """plan_board → tag_map → apply. An empty plan → 0 and NO read."""
    plan = plan_board(out, session_iso, sub_k)
    if not plan:
        return 0
    return apply(plan, tag_map([k for _, k in plan], read=read))


def tag_watch(rows: list, session_iso: str, *, read=None) -> int:
    """plan_watch → tag_map → apply. An empty plan → 0 and NO read."""
    plan = plan_watch(rows, session_iso)
    if not plan:
        return 0
    return apply(plan, tag_map([k for _, k in plan], read=read))


__all__ = ["TAG_KEYS", "tag_map", "plan_board", "plan_watch", "apply", "tag_board", "tag_watch"]
