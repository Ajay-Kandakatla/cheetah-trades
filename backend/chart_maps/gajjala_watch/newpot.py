"""🆕 New potentials on the 👀 Watch — one chip strip above the board (2026-11-30, SPEC loudmac REV 2 §3.4, WP-2).

Ajay 2026-11-30 ~00:30 ET, verbatim: "Add mac notifications for me on the Bull and Kiss and fly for new intraday
entries.. Like Vesi for example.. I need special attention on such stocks... But the timing is very short for such
stocks" · "I think you are already adding a new tag for new potential in watch right ?" (no such tag existed) · "I might
be missing them focused on my list already".

WHAT. `section()` = the board's `newpot` block: this session's GG5 🧠 tracker docs of GC.ATTENTION_SETUPS (🚩 Bull Flag,
💋 EMA Kiss & Fly, 🌀 Intraday VCP) whose 🧠 push RANG and that are
  * still a potential (the last `state_path` step is forming / armed | building), or
  * whose A+ BROKE at or after the ring within C.NEWPOT_APLUS_LINGER_MIN minutes of now.
ONE engine per word, each pinned equal by a test, none typed twice here:
  * "rang"     = `alerts.potential_rang_at`'s rule, called on the doc in hand (`rang_at_et`);
  * "broke"    = `stages.steps` — the 🧠 tab's "✅ broke HH:MM" (`pot_all._broke_at`): the tracker's `aplus` step, or the
                 live A+ that RANG merged when the path has none. A stopped / partial / triggered-only path is never a
                 break (BAK 2026-11-24) [fixed: C2];
  * "A+ rang"  = ONE `tab._entry_times` read (D10 tri-state: None = unknown). 🎯 only when it rang; a refused A+ says
                 "broke HH:MM · no alert rang" (`tab.NO_RING_TEXT`) [fixed: C3].
His ✓ (`seen`, owner POST) carries the chip's identity — the name in the path and the chip's `broke_et` in the body
(null while live) — and stores `{broke_et, at}` per folded name in the FIFTH doc of COLL_LIST (`C.NEWPOT_DOC_ID`). The
server hides ONLY that exact (fold, broke_et) pair: a ✓ on the live chip never hides the 🎯 chip of a break that lands in
the same minute (review fix 2026-11-30 — a wall-clock `seen_at` against a minute-precision break clock hid the 10:40 🎯
for a ✓ tapped at 10:40:50 on a chip still showing live); a later A+ break (another broke_et) shows it again (HIS CALL
#17) [fixed: C7]. 🚫 names (`auto.broker_gate`) are left out; a broker fault fails open (HIS CALL #6).

READS: the session's tracker docs (`auto._tracker_docs`, projected), ONE `tab._entry_times` (only when a candidate rang),
the 🚫 list, the newpot doc. WRITES: only `seen` (his ✓). No gate, trigger, threshold, push or tracker change. Display
only — UNMEASURED.
"""
from __future__ import annotations

import importlib
import logging
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC

from . import colls as CO
from . import constants as C

log = logging.getLogger("chart_maps.gajjala_watch.newpot")
ET = ZoneInfo("America/New_York")
AUTO_MODULE = "chart_maps.gajjala_watch.auto"


def _store():
    """The 🚩 five-minute tab's store (tests replace this function — the tags._store pattern)."""
    from chart_maps.gajjala import store as ST
    return ST.default()


# ── the three words, each off its ONE engine ─────────────────────────────────────────────────────────────────────
class _DocInHand:
    """A one-doc stand-in for the store `alerts.potential_rang_at` reads (its `get_potential`) — the rule runs on the
    doc already read, never a second find."""

    def __init__(self, doc):
        self._doc = doc

    def get_potential(self, *_a, **_k):
        return self._doc


def rang_at_et(doc) -> Optional[str]:
    """"HH:MM" when this 🧠 tracker doc's push RANG — `alerts.potential_rang_at`'s own rule on the doc in hand."""
    if not isinstance(doc, dict):
        return None
    from chart_maps.gajjala import alerts as AL
    return AL.potential_rang_at(_DocInHand(doc), doc.get("date"), str(doc.get("symbol") or ""), doc.get("setup"))


def live_kind(doc) -> Optional[str]:
    """The potential kind of the LAST `state_path` step (GC.POTENTIAL_STATE with a kind in GC.POTENTIAL_KINDS), else
    None (died: partial / invalid / none / aplus / triggered / stopped / forming with no kind / no path)."""
    path = doc.get("state_path") if isinstance(doc, dict) else None
    last = path[-1] if isinstance(path, list) and path else None
    if isinstance(last, dict) and last.get("state") == GC.POTENTIAL_STATE and last.get("kind") in GC.POTENTIAL_KINDS:
        return last["kind"]
    return None


def broke_at(doc, *, entry_at: Optional[str] = None) -> Optional[str]:
    """"HH:MM" of the FIRST 🎯 A+ step of `stages.steps(doc, entry_at=…)` at or after the ring (one ET day: the "HH:MM"
    strings order, as stages does). None when no such step — a stopped / partial / triggered-only path is never a break
    (the pot_all._broke_at rule) [fixed: C2]."""
    from chart_maps.gajjala import stages as SG
    rang = rang_at_et(doc)
    if rang is None:
        return None
    for s in SG.steps(doc, entry_at=entry_at):
        if s.get("stage") != "aplus":
            continue
        at = SG.clock_of(s.get("at_et"))
        if at is not None and at >= rang:
            return at
    return None


def aplus_rang(entries: Optional[dict], iso: str, sym: str, setup: str, rang_et: Optional[str]) -> Optional[bool]:
    """Did the live A+ alert of (session, SYM, setup) ring at or after the 🧠 ring? None = unknown (`tab._entry_times`
    answered None — D10); True / False otherwise [fixed: C3]."""
    if entries is None:
        return None
    from chart_maps.gajjala import stages as SG
    e = SG.clock_of(entries.get((iso, (sym or "").upper(), setup)))
    return bool(e is not None and isinstance(rang_et, str) and e >= rang_et)


# ── clocks ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _et(now) -> datetime:
    if now is None:
        return datetime.now(ET)
    return now.replace(tzinfo=ET) if now.tzinfo is None else now.astimezone(ET)


def _at_et(iso, hhmm) -> Optional[datetime]:
    """The aware ET datetime of an "HH:MM" on the session `iso`; None when either is unreadable."""
    try:
        d = date.fromisoformat(str(iso)[:10])
        h, m = str(hhmm).split(":")
        return datetime.combine(d, dtime(int(h), int(m)), tzinfo=ET)
    except (TypeError, ValueError):
        return None


def _aware(x) -> Optional[datetime]:
    """A stored stamp (aware / naive-UTC datetime or ISO string) → an aware datetime, else None."""
    if isinstance(x, datetime):
        return x if x.tzinfo is not None else x.replace(tzinfo=timezone.utc)
    if isinstance(x, str) and x:
        try:
            t = datetime.fromisoformat(x.replace("Z", "+00:00"))
        except ValueError:
            return None
        return t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)
    return None


# ── the items ────────────────────────────────────────────────────────────────────────────────────────────────────
def _meta() -> dict:
    return {k: (e, label) for k, e, label in GC.SUBS}


def _ring_dt(doc) -> Optional[datetime]:
    push = doc.get("push") if isinstance(doc.get("push"), dict) else {}
    return _aware(push.get("at")) or _at_et(doc.get("date"), rang_at_et(doc))


def item(doc, now, *, entries: Optional[dict]) -> Optional[dict]:
    """One chip of a tracker doc, or None (not one of the three setups, not rang, graveyard, a break older than the
    linger, or no longer a potential and never broke)."""
    from chart_maps.gajjala import ledger as LG
    from chart_maps.gajjala import potential as PT
    from chart_maps.gajjala import tab as GT
    if not isinstance(doc, dict) or doc.get("setup") not in GC.ATTENTION_SETUPS:
        return None
    rang = rang_at_et(doc)
    if rang is None or doc.get("graveyard_on"):
        return None
    setup = doc["setup"]
    sym = str(doc.get("symbol") or "").upper()
    iso = str(doc.get("date") or "")[:10]
    if not sym or not iso:
        return None
    entry_at = entries.get((iso, sym, setup)) if entries else None
    b = broke_at(doc, entry_at=entry_at)
    kind = None
    if b is not None:
        b_dt = _at_et(iso, b)
        if b_dt is None or _et(now) - b_dt > timedelta(minutes=C.NEWPOT_APLUS_LINGER_MIN):
            return None
    else:
        kind = live_kind(doc)
        if kind is None:
            return None
    last = doc.get("last") if isinstance(doc.get("last"), dict) else {}
    push = doc.get("push") if isinstance(doc.get("push"), dict) else {}
    trig = LG._num(last.get("trigger"))
    trig = trig if trig is not None else LG._num(push.get("trigger"))
    stop = LG._num(last.get("stop"))
    stop = stop if stop is not None else LG._num(push.get("stop"))
    ar = aplus_rang(entries, iso, sym, setup, rang)
    px_t, px_s = GT._px(trig), GT._px(stop)
    if b is None:
        text = C.NEWPOT_TEXT_LIVE.format(rang=rang, trigger=px_t, stop=px_s, state=PT.KIND_LABEL.get(kind, kind))
    elif ar is True:
        text = C.NEWPOT_TEXT_BROKE.format(broke=b, trigger=px_t, stop=px_s)
    elif ar is False:
        text = C.NEWPOT_TEXT_BROKE_NORING.format(broke=b, no_ring=GT.NO_RING_TEXT, trigger=px_t, stop=px_s)
    else:
        text = C.NEWPOT_TEXT_BROKE_UNKNOWN.format(broke=b, trigger=px_t, stop=px_s)
    emoji, label = _meta().get(setup, ("", setup))
    url = doc.get("url") if isinstance(doc.get("url"), str) and doc.get("url") else PT.deep_link(sym, setup)
    return {"symbol": sym, "setup": setup, "emoji": emoji, "label": label, "state": kind if b is None else "aplus",
            "aplus_rang": ar, "trigger": trig, "stop": stop, "rang_et": rang, "broke_et": b, "text": text, "url": url}


def items(docs, *, now, seen: dict, blocked, entries: Optional[dict]) -> list:
    """The served chips: 🚫 folds dropped; a ✓'d fold dropped ONLY when the ✓ named this chip's own `broke_et` (None =
    the live chip) — any other break shows [fixed: C7, review 2026-11-30]; one chip per fold (the newest ring); newest
    ring first, then symbol. `seen` = read_seen's {FOLD: broke_et | None}."""
    seen = seen if isinstance(seen, dict) else {}
    blocked = blocked or frozenset()
    best: dict = {}
    for d in docs if isinstance(docs, list) else ():
        try:
            it = item(d, now, entries=entries)
        except Exception as exc:                                    # noqa: BLE001 — one doc never blanks the strip
            log.warning("gajjala watch 🆕: a tracker doc could not be read: %s", type(exc).__name__)
            continue
        if it is None:
            continue
        k = CO.fold(it["symbol"])
        if k in blocked:
            continue
        if k in seen and seen[k] == it["broke_et"]:
            continue
        ring = _ring_dt(d) or datetime.min.replace(tzinfo=timezone.utc)
        if k not in best or ring > best[k][0]:
            best[k] = (ring, it)
    out = sorted(best.values(), key=lambda x: x[1]["symbol"])
    out.sort(key=lambda x: x[0], reverse=True)
    return [it for _r, it in out]


# ── reads ────────────────────────────────────────────────────────────────────────────────────────────────────────
MALFORMED = object()                                                # a ✓ body / stored entry that names no chip


def seen_broke(v):
    """A ✓'s `broke_et` when `v` is a valid one — None (the live chip) or an ET "HH:MM" (`stages.clock_of`) — else the
    MALFORMED sentinel. ONE validator for the POST body and the stored entry."""
    from chart_maps.gajjala import stages as SG
    if v is None:
        return None
    return v if SG.clock_of(v) is not None else MALFORMED


def read_seen(cs, siso: str) -> dict:
    """{FOLD: broke_et | None} of the newpot doc when its `session` is `siso`, else {}. An entry is
    `{"broke_et": None | "HH:MM", "at": ISO}`; a malformed entry (no dict, no `broke_et` key, a bad clock) is skipped
    — the chip shows (display fails open); a fault → {} and ONE log line."""
    try:
        c = cs.get("list") if isinstance(cs, dict) else None
        doc = c.find_one({"_id": C.NEWPOT_DOC_ID}) if c is not None else None
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala watch 🆕: the ✓ doc is unreadable: %s", type(exc).__name__)
        return {}
    if not isinstance(doc, dict) or doc.get("session") != siso or not isinstance(doc.get("seen"), dict):
        return {}
    out = {}
    for k, v in doc["seen"].items():
        if not (isinstance(k, str) and k and isinstance(v, dict) and "broke_et" in v):
            continue
        b = seen_broke(v["broke_et"])
        if b is not MALFORMED:
            out[k] = b
    return out


def _entry_times(st, siso: str) -> Optional[dict]:
    """ONE `tab._entry_times` read for the session (tags.py does its own); a raise → None (unknown, D10)."""
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala import variant as V
    try:
        return GT._entry_times(st, [date.fromisoformat(siso[:10])], V.GG5)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala watch 🆕: the A+ alerts are unreadable: %s", type(exc).__name__)
        return None


def _blocked(AUTO, st) -> frozenset:
    """🚫 folds through `auto.broker_gate` (the ONE list); a fault → empty (fail open, HIS CALL #6)."""
    from chart_maps.gajjala import variant as V
    try:
        folds, _fault = AUTO.broker_gate({V.GG5.key: st})
        return frozenset(folds or ())
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala watch 🆕: the 🚫 list is unreadable: %s", type(exc).__name__)
        return frozenset()


def section(cs, siso: str, now, *, is_today: bool, store=None) -> Optional[dict]:
    """The board's `newpot` block, or None (switch off, not today's session, nothing to show). A tracker read fault →
    {"state": "unreadable", …} (unknown is never "nothing")."""
    if not C.NEWPOT_ON or not is_today:
        return None
    st = store if store is not None else _store()
    AUTO = importlib.import_module(AUTO_MODULE)
    docs = AUTO._tracker_docs(st, siso, fields=C.NEWPOT_TRACKER_FIELDS)
    if docs is None:
        return {"state": "unreadable", "text": C.NEWPOT_UNREADABLE, "items": []}
    cand = [d for d in docs if d.get("setup") in GC.ATTENTION_SETUPS and rang_at_et(d) is not None]
    if not cand:
        return None                                                 # no A+ read, no 🚫 read, no ✓ read
    entries = _entry_times(st, siso)
    its = items(cand, now=now, seen=read_seen(cs, siso), blocked=_blocked(AUTO, st), entries=entries)
    if not its:
        return None
    return {"state": "ok", "items": its, "lead": C.NEWPOT_LEAD, "seen_label": C.NEWPOT_SEEN_LABEL,
            "seen_title": C.NEWPOT_SEEN_TITLE}


# ── his ✓ ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _seen_answer(state: str, sym: Optional[str]) -> dict:
    return {"state": state, "symbol": sym, "text": None if state == C.NEWPOT_SEEN_STATES[0] else C.NEWPOT_SEEN_ERROR}


def seen(symbol, broke_et=MALFORMED, *, by, db=None, now=None) -> dict:
    """His ✓ on ONE chip: `seen.<FOLD>` = {broke_et, at: now ISO UTC} on the newpot doc of today's board session; a doc
    of another session is reset. `broke_et` is the chip's own (None while live, else "HH:MM"); anything else — absent,
    a number, "10:4", "10:40:50" — is refused with nothing written. -> {state ∈ C.NEWPOT_SEEN_STATES, symbol, text}.
    Never raises (a fault → "error" + C.NEWPOT_SEEN_ERROR)."""
    from .store import normalize
    sym = normalize(symbol)
    if sym is None:
        return _seen_answer(C.NEWPOT_SEEN_STATES[1], None)
    b = seen_broke(broke_et) if broke_et is not MALFORMED else MALFORMED
    if b is MALFORMED:
        return _seen_answer(C.NEWPOT_SEEN_STATES[1], sym)
    try:
        from . import payload as PL
        t = _aware(now) if now is not None else datetime.now(timezone.utc)
        t = t.astimezone(timezone.utc)
        cs = CO.colls(db)
        if cs is None:
            return _seen_answer(C.NEWPOT_SEEN_STATES[1], sym)
        siso = PL.session_iso(t)
        k = CO.fold(sym)                                            # "BRK-B": no "." — safe as a map key
        at = {"broke_et": b, "at": t.isoformat()}
        who = by if isinstance(by, str) else None
        r = cs["list"].update_one({"_id": C.NEWPOT_DOC_ID, "session": siso},
                                  {"$set": {f"seen.{k}": at, "updated_at": t, "by": who}})
        if not getattr(r, "matched_count", 0):
            cs["list"].update_one({"_id": C.NEWPOT_DOC_ID},
                                  {"$set": {"session": siso, "seen": {k: at}, "updated_at": t, "by": who}}, upsert=True)
        return _seen_answer(C.NEWPOT_SEEN_STATES[0], sym)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala watch 🆕: ✓ %s could not be saved: %s", sym, type(exc).__name__)
        return _seen_answer(C.NEWPOT_SEEN_STATES[1], sym)


def rules_line() -> str:
    """The ⓘ rule sentence — the setup labels from GC.SUBS and the linger from its constant, at CALL time."""
    meta = _meta()
    setups = ", ".join(f"{meta[s][0]} {meta[s][1]}" for s in GC.ATTENTION_SETUPS if s in meta)
    return C.NEWPOT_RULE.format(setups=setups, linger=C.NEWPOT_APLUS_LINGER_MIN)
