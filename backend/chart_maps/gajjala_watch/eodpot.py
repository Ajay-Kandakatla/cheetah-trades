"""🌙 EOD potentials — a MARK on the 👀 Watch, the ONE list engine (2026-12-02, spec eodpot rev 2 §3.2, WP be-engine).

Ajay 2026-12-02 ~17:45 ET, verbatim (with a screenshot of the 🆕 strip and the empty space right of it): "Can you add a
tag or make the potentials to watch list EOD automatically.. Use this space".

WHAT. A LIST, not a seat. The auto-add already exists — the 🌆 `eodwatch` kind "intact" — and is NOT re-built here. At the
first 👀 loop minute of market session S, `step` judges B = `tab._prev_market_day(S)` ONCE from Gajjala's STORED 🧠
tracker docs: every name whose OWN-session path (`own_path` — the `state_path` steps stamped on B's ET date, so a 🪦 step
of the seat day or later never counts) qualifies under C.EODPOT_READING (`newpot.live_kind` is the ONE state test), all
five GC.SETUPS, 🚫 names out (`auto.broker_gate`), ⛔🩳🔒 adds out (`auto._si_ssr_adds`, while C.EODPOT_SKIP_SI_SSR), his ×
out (`eodwatch.blocked`), and — ONLY when C.EODPOT_MIN_VOLUME is a number — the volume floor through `auto.volume_of`.
His own names are KEPT (they carry the mark). No cap. Kept C.EODPOT_KEEP_SESSIONS sessions (`keep_window`).

It serves no symbol to the loop and owns no row: the payload shows (a) a 🌙 card row right of the 🆕 strip and (b) a
`row["eodpot"]` chip on every Watch card of a 🌙 name. Trigger / stop are B's last stored read, PRINTED only for a
trigger-armed potential whose `ledger.plan_of` is "ok" (`shows_levels`) [C2].

THE DOC `{_id: C.EODPOT_DOC_ID}` (the SEVENTH doc of C.COLL_LIST): entries / removed / dismissed / judged — the 🌆 step
skeleton: FULL reads, ONE `auto._cas` of whole arrays, up to `_CAS_TRIES` re-reads, the caller's `now` on every stamp; a
read fault writes nothing and the session is judged again next minute.

Display only: never a push, alert, gate, trigger, bar fetch or snapshot. UNMEASURED.
"""
from __future__ import annotations

import copy
import logging
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC

from . import colls as CO
from . import constants as C

log = logging.getLogger("chart_maps.gajjala_watch.eodpot")
ET = ZoneInfo("America/New_York")

# the constant tuples, unpacked by position (a test pins every name to its tuple) — never retyped words
_LIVE, _AFTER, _EVERY = C.EODPOT_READINGS[:3]
_R_DISMISSED, _R_NOT_ELIGIBLE, _R_AGED = C.EODPOT_REASONS
_SK_DISMISSED, _SK_NOT_ELIGIBLE, _SK_SI_SSR, _SK_VOL_UNKNOWN, _SK_UNDER_FLOOR = C.EODPOT_SKIP_KEYS
_OFF, _LIST_UNREADABLE, _BROKER_UNREADABLE, _BOARDS_UNREADABLE, _WRITE_FAILED = C.EODPOT_STEP_REASONS
_ST_OK, _ST_UNREADABLE, _ST_OFF = C.EODPOT_STATES


# ── the 🌆 engine's pure helpers — imported, never re-typed (lazy: the house pattern) ─────────────────────────────
def _EW():
    from . import eodwatch as EW
    return EW


def _as_date(x) -> Optional[date]:
    try:
        return _EW()._as_date(x)
    except Exception:                                           # noqa: BLE001 — junk (an int, an object) → None
        return None


def _iso(x) -> str:
    d = _as_date(x)
    return d.isoformat() if d is not None else ""


def _u(t):
    return _EW()._u(t)


def _now(now):
    return _EW()._now(now)


def _str(x):
    return _EW()._str(x)


def _prev_market_day(d: date) -> date:
    return _EW()._prev_market_day(d)


def _on() -> bool:
    """C.EODPOT_ON and the Watch switch (`colls.enabled`), read at call time."""
    return bool(C.EODPOT_ON) and CO.enabled()


def _reading(reading) -> str:
    r = reading if reading is not None else C.EODPOT_READING
    return r if r in C.EODPOT_READINGS else C.EODPOT_READINGS[0]


def _floor() -> Optional[float]:
    """C.EODPOT_MIN_VOLUME when it is a number (the floor is ON), else None (OFF — the built default)."""
    v = C.EODPOT_MIN_VOLUME
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ── PURE ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def keep_window(session) -> list:
    """The last C.EODPOT_KEEP_SESSIONS market sessions, `session` included, oldest first — `context.history_window(
    next_market_day(S), N)` (the `eodwatch.keep_window` rule). [] when the session is unreadable."""
    d = _as_date(session)
    if d is None:
        return []
    from catalysts.medical.reaction import next_market_day     # lazy: the house calendar
    from chart_maps.gajjala import context as CX
    return list(CX.history_window(next_market_day(d), C.EODPOT_KEEP_SESSIONS))


def _window_isos(session) -> set:
    return {d.isoformat() for d in keep_window(session)}


def _step_dt(step) -> Optional[datetime]:
    """A `state_path` step's `at` as an aware ET datetime (`newpot._aware`), else None — never guessed."""
    from . import newpot as NP
    t = NP._aware(step.get("at")) if isinstance(step, dict) else None
    return t.astimezone(ET) if t is not None else None


def own_path(doc, b_iso) -> list:
    """The `state_path` steps (dicts, stored order) whose `at` falls on B's ET date — point in time: a 🪦 step of the
    seat day or a later day is NOT own; a step whose `at` cannot be read is NOT own."""
    b = _as_date(b_iso)
    path = doc.get("state_path") if isinstance(doc, dict) else None
    if b is None or not isinstance(path, list):
        return []
    out = []
    for s in path:
        t = _step_dt(s)
        if t is not None and t.date() == b:
            out.append(s)
    return out


def _eligible(doc, b_iso: str) -> bool:
    return (isinstance(doc, dict) and doc.get("setup") in GC.SETUPS and bool(b_iso)
            and doc.get("graveyard_on") != b_iso)


def cut_kind(doc, b_iso) -> Optional[str]:
    """The potential kind at the end of B on the doc's OWN path (`newpot.live_kind`), else None. None when the doc was
    graveyarded ON B or its setup is not one of GC.SETUPS."""
    from . import newpot as NP
    b = _iso(b_iso)
    if not _eligible(doc, b):
        return None
    return NP.live_kind({"state_path": own_path(doc, b)})


def _passes(step) -> bool:
    """One step "passes" = `newpot.live_kind` on the one-step path — the state / kind test is never re-typed."""
    from . import newpot as NP
    return NP.live_kind({"state_path": [step]}) is not None


def was_potential(doc, b_iso, *, since: Optional[datetime] = None) -> bool:
    """Any OWN step (stamped strictly after `since`, when given) that passes `live_kind`."""
    return bool(_hits_since(doc, _iso(b_iso), since))


def _hits_since(doc, b: str, since) -> list:
    if not _eligible(doc, b):
        return []
    return [s for s in own_path(doc, b) if _passes(s) and (since is None or _step_dt(s) > since)]


def _qual_steps(doc, b_iso, reading, close) -> list:
    """The OWN steps that make the doc qualify under `reading` (stored order) — the LAST one dates the candidate."""
    b = _iso(b_iso)
    if not _eligible(doc, b):
        return []
    r = _reading(reading)
    own = own_path(doc, b)
    if r == _LIVE:
        return own[-1:] if cut_kind(doc, b) is not None else []
    if r == _AFTER:
        if close is None:
            return []
        pre = [s for s in own if _step_dt(s) <= close]
        return (pre[-1:] if pre and _passes(pre[-1]) else []) + _hits_since(doc, b, close)
    return _hits_since(doc, b, None)


def qualifies(doc, b_iso, reading, *, close_at: Optional[datetime]) -> bool:
    """`live_at_cut` → `cut_kind` is not None · `after_close` → the last own step at or before `close_at` passes
    `live_kind`, or `was_potential(since=close_at)` · `every` → `was_potential`. Unknown reading → the first. A doc
    graveyarded ON B never qualifies."""
    return bool(_qual_steps(doc, b_iso, reading, close_at))


def close_at(base) -> Optional[datetime]:
    """B's regular close (`reaction.rth_close_time` — 13:00 on a half day) as an aware ET datetime; None for junk."""
    b = _as_date(base)
    if b is None:
        return None
    from catalysts.medical.reaction import rth_close_time
    try:
        return datetime.combine(b, rth_close_time(b), tzinfo=ET)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌙: close time unreadable: %s", type(exc).__name__)
        return None


def levels_of(doc) -> tuple:
    """(trigger, stop, plan) — `last.*` else `push.*` through `ledger._num` (newpot.item's own order); plan =
    `ledger.plan_of(trigger, stop)[0]`. Stored as read; printed only by `shows_levels` [C2]."""
    from chart_maps.gajjala import ledger as LG
    doc = doc if isinstance(doc, dict) else {}
    last = doc.get("last") if isinstance(doc.get("last"), dict) else {}
    push = doc.get("push") if isinstance(doc.get("push"), dict) else {}
    trig = LG._num(last.get("trigger"))
    trig = trig if trig is not None else LG._num(push.get("trigger"))
    stop = LG._num(last.get("stop"))
    stop = stop if stop is not None else LG._num(push.get("stop"))
    return trig, stop, LG.plan_of(trig, stop)[0]


def shows_levels(kind, plan) -> bool:
    """Trigger / stop print ONLY for a trigger-armed potential whose plan is `ledger.PLANS[0]` [C2]."""
    from chart_maps.gajjala import ledger as LG
    return kind == GC.POTENTIAL_KINDS[0] and plan == LG.PLANS[0]


def candidates(tdocs_by_src: dict, base, *, reading: Optional[str] = None) -> tuple:
    """({FOLD: cand}, stats) — ONE cand per fold across every read source, picked by (cut_kind first, armed first,
    the newest last qualifying own step, `auto._setup_rank`) (HIS CALL #12); `setups` = every qualifying setup of
    the fold in that order. stats = {reading, n_docs, n_names}."""
    from chart_maps.gajjala import potential as PT
    from chart_maps.gajjala import stages as SG
    from . import auto as AUTO
    b = _as_date(base)
    b_iso = b.isoformat() if b is not None else ""
    r = _reading(reading)
    close = close_at(b) if r == _AFTER else None
    n_docs, names = 0, set()
    by_fold: dict = {}
    for src, docs in (tdocs_by_src.items() if isinstance(tdocs_by_src, dict) else ()):
        for d in docs or []:
            if not isinstance(d, dict):
                continue
            n_docs += 1
            sym = _str(d.get("symbol"))
            if sym is None:
                continue
            k = CO.fold(sym)
            names.add(k)
            hits = _qual_steps(d, b_iso, r, close)
            if not hits:
                continue
            kind = cut_kind(d, b_iso)
            ts = _step_dt(hits[-1]).timestamp()
            key = (0 if kind else 1, 0 if kind == GC.POTENTIAL_KINDS[0] else 1, -ts, AUTO._setup_rank(d.get("setup")))
            by_fold.setdefault(k, []).append((key, src, d, kind, hits[-1]))
    cands: dict = {}
    for k, rows in by_fold.items():
        rows.sort(key=lambda x: x[0])
        _key, src, d, kind, last = rows[0]
        setups: list = []
        for row in rows:
            if row[2]["setup"] not in setups:
                setups.append(row[2]["setup"])
        sym = CO.house(d["symbol"])
        trig, stop, plan = levels_of(d)
        url = d.get("url") if isinstance(d.get("url"), str) and d.get("url") else PT.deep_link(sym, d["setup"])
        c = {"symbol": sym, "base_date": b_iso, "setup": d["setup"], "setups": setups, "kind": kind,
             "live": kind is not None, "at_et": SG.clock_of(last.get("at_et")), "trigger": trig, "stop": stop,
             "plan": plan, "url": url, "source": src, "_ts": -_key[2]}
        if kind is None:
            c["steps"] = [{"stage": s["stage"], "at_et": s["at_et"]}
                          for s in SG.steps({"state_path": own_path(d, b_iso)})]
        cands[k] = c
    return cands, {"reading": r, "n_docs": n_docs, "n_names": len(names)}


def _order_key(c) -> tuple:
    return (0 if c.get("live") else 1, 0 if c.get("kind") == GC.POTENTIAL_KINDS[0] else 1,
            -float(c.get("_ts") or 0.0), c.get("symbol") or "")


def select(cands: dict, *, bk, si_k, blocked_k, sets: Optional[dict] = None) -> tuple:
    """(kept [cand] in ORDER, skipped {key: [SYM]}) — the tests in C.EODPOT_SKIP_KEYS order: his × → "dismissed", 🚫 →
    "not_eligible", ⛔🩳🔒 add → "si_ssr" (while C.EODPOT_SKIP_SI_SSR), and ONLY with a floor: `auto.volume_of` None →
    "volume_unknown", under C.EODPOT_MIN_VOLUME → "under_floor" (exactly at the floor is kept). His own names are KEPT.
    No cap. Order: live first, armed first, newest first, symbol."""
    from . import auto as AUTO
    skipped: dict = {k: [] for k in C.EODPOT_SKIP_KEYS}
    bk, si_k, blocked_k = set(bk or ()), set(si_k or ()), set(blocked_k or ())
    floor = _floor()
    sets = sets if isinstance(sets, dict) else {}
    kept = []
    for key, c in (cands or {}).items():
        sym = c["symbol"]
        if key in blocked_k:
            skipped[_SK_DISMISSED].append(sym)
            continue
        if key in bk:
            skipped[_SK_NOT_ELIGIBLE].append(sym)
            continue
        if C.EODPOT_SKIP_SI_SSR and key in si_k:
            skipped[_SK_SI_SSR].append(sym)
            continue
        if floor is not None:
            scan_by = sets.get("scan_by") if isinstance(sets.get("scan_by"), dict) else {}
            vol, src = AUTO.volume_of(sym, (scan_by.get(AUTO._up(sym)) or {}).get("last"), sets.get("trackers"))
            if vol is None:
                skipped[_SK_VOL_UNKNOWN].append(sym)
                continue
            if vol < floor:
                skipped[_SK_UNDER_FLOOR].append(sym)
                continue
            c = dict(c, volume=vol, volume_source=src)
        kept.append(c)
    kept.sort(key=_order_key)
    return kept, {k: sorted(v) for k, v in skipped.items()}


# ── I/O (never raise; every fault → no write) ─────────────────────────────────────────────────────────────────────
def judge(seat, *, stores, reading: Optional[str] = None) -> tuple:
    """(cands, stats, sets | None, si_k) of B = `tab._prev_market_day(S)` — ONE `auto._tracker_docs` per
    `auto.read_sources()`, ONE `auto._si_ssr_adds`; ONLY with a floor, ONE `auto.shared_sets`. No bar fetch, no
    snapshot, no network. Any raise / a None tracker set → `eodwatch._Unreadable`."""
    from chart_maps.gajjala import variant as V
    from . import auto as AUTO
    Unreadable = _EW()._Unreadable
    s = _as_date(seat)
    if s is None:
        raise Unreadable("session")
    b = _prev_market_day(s)
    b_iso = b.isoformat()
    stores = stores if isinstance(stores, dict) else {}
    try:
        tdocs = {k: AUTO._tracker_docs(stores.get(k), b_iso, C.EODPOT_TRACKER_FIELDS) for k in AUTO.read_sources()}
    except Exception as exc:                                    # noqa: BLE001
        raise Unreadable(type(exc).__name__) from exc
    if any(v is None for v in tdocs.values()):
        raise Unreadable("trackers")
    si_k = AUTO._si_ssr_adds(None, tdocs)
    sets = None
    if _floor() is not None:
        st = stores.get(V.GG5.key)
        if st is None:
            raise Unreadable("no store")
        try:
            sets = AUTO.shared_sets(b, store=st, tracker_docs=tdocs.get(V.GG5.key))
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala watch 🌙: the volume read failed: %s", type(exc).__name__)
            raise Unreadable(type(exc).__name__) from exc
        if sets.get("trackers") is None:
            raise Unreadable("trackers")
    cands, stats = candidates(tdocs, b, reading=reading)
    return cands, stats, sets, si_k


def read_doc(cs) -> Optional[dict]:
    """The FULL 🌙 doc (no projection) — {} when missing or when the answer is not THIS doc (`_id` check, rule 14);
    None on a fault. Never raises."""
    c = cs.get("list") if isinstance(cs, dict) else None
    if c is None:
        return None
    try:
        d = c.find_one({"_id": C.EODPOT_DOC_ID})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌙: eodpot doc unreadable: %s", type(exc).__name__)
        return None
    return d if isinstance(d, dict) and d.get("_id") == C.EODPOT_DOC_ID else {}


def _entries(doc) -> list:
    """Deep copies of the doc's well-formed entries (a dict, a non-blank str symbol, a str session, a bool live),
    `added_at` as aware UTC (ms) so an unchanged doc compares equal. Stored order."""
    out = []
    for e in (doc.get("entries") if isinstance(doc, dict) else None) or []:
        if not (isinstance(e, dict) and _str(e.get("symbol")) and isinstance(e.get("session"), str)
                and isinstance(e.get("live"), bool)):
            continue
        e = copy.deepcopy(e)
        if "added_at" in e:
            e["added_at"] = _u(e["added_at"])
        out.append(e)
    return out


def entries_of(doc, session) -> list:
    """The entries whose `session` is inside `keep_window(S)` — ONE per fold (the newest `session` wins), stored
    order. [] for an unreadable session."""
    win = _window_isos(session)
    if not win:
        return []
    es = [e for e in _entries(doc) if e["session"] in win]
    best: dict = {}
    for i, e in enumerate(es):
        k = CO.fold(e["symbol"])
        if k not in best or e["session"] > es[best[k]]["session"]:
            best[k] = i
    keep = set(best.values())
    return [e for i, e in enumerate(es) if i in keep]


def _removed_rec(sym, session_iso, now, reason, text=None) -> dict:
    return _EW()._removed_rec(sym, session_iso, now, reason, text)


def _entry_of(c: dict, s_iso: str, now) -> dict:
    e = {k: copy.deepcopy(v) for k, v in c.items() if not k.startswith("_")}
    e.update(session=s_iso, added_at=now)
    return e


def merge(entries: list, s_iso, kept: list, now) -> tuple:
    """(entries, gone) — entries outside `keep_window(S)` leave as removed "aged"; an entry of a re-kept fold is
    REPLACED; the new S entries are appended in `kept` order."""
    s = _iso(s_iso)
    win = _window_isos(s)
    now = _u(now)
    new_k = {CO.fold(c["symbol"]) for c in kept or []}
    out, gone = [], []
    for e in entries or []:
        if CO.fold(e["symbol"]) in new_k:
            continue
        if e.get("session") not in win:
            gone.append(_removed_rec(e["symbol"], s, now, _R_AGED))
            continue
        out.append(e)
    for c in kept or []:
        out.append(_entry_of(c, s, now))
    return out, gone


def _early(reason, n: int = 0) -> dict:
    return {"n": int(n), "judged": None, "kept": [], "removed": [], "reason": reason, "changed": False}


def _near(s: date) -> set:
    return {s.isoformat(), _prev_market_day(s).isoformat()}


def _compute(doc, now, s: date, b_iso: str, picked, bk) -> tuple:
    from chart_maps.gajjala import tab as GT                   # the 🚫 word (eodwatch / auto use it too)
    EW = _EW()
    s_iso = s.isoformat()
    entries, removed = _entries(doc), EW._pairs(doc, "removed")
    dismissed, judged = EW._pairs(doc, "dismissed"), EW._judged(doc)
    stored = copy.deepcopy((entries, removed, dismissed, judged))
    kept: list = []
    judged_now = None
    if picked is not None and b_iso not in judged:
        cands, stats, sets, si_k = picked
        kept, sk = select(cands, bk=bk, si_k=si_k, blocked_k=EW.blocked(doc, s_iso), sets=sets)
        judged[b_iso] = {"at": now, "reading": stats["reading"], "floor": C.EODPOT_MIN_VOLUME,
                         "n_docs": stats["n_docs"], "n_names": stats["n_names"], "n_kept": len(kept), "skipped": sk}
        judged_now = b_iso
    entries, gone = merge(entries, s_iso, kept, now)
    if C.AUTO_NOT_ELIGIBLE_REMOVES and bk:
        stay = []
        for e in entries:
            if CO.fold(e["symbol"]) in bk:
                gone.append(_removed_rec(e["symbol"], s_iso, now, _R_NOT_ELIGIBLE, GT.BROKER_FLAG_TEXT))
            else:
                stay.append(e)
        entries = stay
    win = _window_isos(s_iso)
    near = _near(s)
    removed = [r for r in removed + gone if r.get("session") in win]
    dismissed = [r for r in dismissed if r.get("session") in near]
    judged = {k: v for k, v in judged.items() if k == b_iso}
    new = {"entries": entries, "removed": removed, "dismissed": dismissed, "judged": judged}
    res = {"n": len(entries_of(new, s_iso)), "judged": judged_now, "kept": [c["symbol"] for c in kept],
           "removed": [r["symbol"] for r in gone], "reason": None,
           "changed": (entries, removed, dismissed, judged) != stored}
    return res, new


def step(now, session, *, db=None, dry: bool = False, stores: Optional[dict] = None) -> dict:
    """THE minute step -> {n (entries of S), judged (B ISO when judged this minute, else None), kept, removed, reason,
    changed[, writes]} — NO `symbols` key (the list adds no name to the loop). In order: off → no read at all; the
    FULL doc (a fault or an unreadable session → "list_unreadable"); the 🚫 gate (a fault → "broker_unreadable",
    nothing judged, nothing written); B not judged yet → `judge` (a fault → "boards_unreadable", no write — judged again
    next minute) → `select` → `merge` → `judged[B]`; 🚫 entries leave ("not_eligible"); prune; ONE compare-and-set
    when changed (dry → `writes`, nothing written). Never raises."""
    if not _on():
        return _early(_OFF)
    try:
        return _step(now, session, db=db, dry=dry, stores=stores)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌙: step failed: %s", type(exc).__name__)
        return _early(_LIST_UNREADABLE)


def _step(now, session, *, db, dry, stores) -> dict:
    from . import auto as AUTO
    from .store import _CAS_TRIES
    EW = _EW()
    s = _as_date(session)
    if s is None:
        return _early(_LIST_UNREADABLE)
    now = _now(now)
    cs = CO.colls(db)
    doc = read_doc(cs)
    if doc is None:
        return _early(_LIST_UNREADABLE)
    s_iso = s.isoformat()
    stores = stores if stores is not None else AUTO._default_stores()
    bk, bfault = AUTO.broker_gate(stores)
    if bfault:
        return _early(_BROKER_UNREADABLE, len(entries_of(doc, s_iso)))
    b_iso = _prev_market_day(s).isoformat()
    picked = None
    if b_iso not in EW._judged(doc):
        try:
            picked = judge(s, stores=stores)
        except EW._Unreadable:
            return _early(_BOARDS_UNREADABLE, len(entries_of(doc, s_iso)))
    res: dict = {}
    for _ in range(_CAS_TRIES):
        res, new = _compute(doc, now, s, b_iso, picked, bk)
        if dry:
            res["writes"] = new
            return res
        if not res["changed"]:
            return res
        try:
            if AUTO._cas(cs["list"], doc, dict(new, updated_at=now, by=AUTO.BY_LOOP), doc_id=C.EODPOT_DOC_ID):
                return res
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala watch 🌙: eodpot write failed: %s", type(exc).__name__)
            break
        doc = read_doc(cs)
        if doc is None:
            break
    log.warning("gajjala watch 🌙: the eodpot write did not land")
    after = read_doc(cs)
    return _early(_WRITE_FAILED, len(entries_of(after, s_iso)) if after else 0)


def _answer(state: str, sym) -> dict:
    return {"state": state, "symbol": sym}


def dismiss(symbol, *, by, db=None, now=None) -> dict:
    """His × (api.py DELETE) — the 🌆 template: EVERY DELETE records (symbol, today's session S, via
    C.EODPOT_VIA) once per (fold, S), entry or not, and removes the fold's entries (removed "dismissed"); already
    recorded and no entry → NO write. The pair blocks the mark for S and the next session (`eodwatch.blocked`).
    -> {state ∈ auto.STATES_DISMISS, symbol}. A non-ticker → "absent" without a read; a fault or `_CAS_TRIES` lost
    writes → "error". Never raises."""
    from . import auto as AUTO
    from . import build as BLD
    from .store import _CAS_TRIES, normalize
    ok, absent, error = AUTO.STATES_DISMISS[:3]
    try:
        sym = normalize(symbol)
    except Exception:                                           # noqa: BLE001
        sym = None
    if sym is None:
        return _answer(absent, None)
    try:
        now = _now(now)
        cs = CO.colls(db)
        if cs is None:
            return _answer(error, sym)
        s = BLD.session_of(now)[0]
        iso = s.isoformat()
        win, near = _window_isos(iso), _near(s)
        k = CO.fold(sym)
        EW = _EW()
        for _ in range(_CAS_TRIES):
            doc = read_doc(cs)
            if doc is None:
                return _answer(error, sym)
            entries, removed, dismissed = _entries(doc), EW._pairs(doc, "removed"), EW._pairs(doc, "dismissed")
            hit = [e for e in entries if CO.fold(e["symbol"]) == k]
            state = ok if hit else absent
            if hit:
                entries = [e for e in entries if CO.fold(e["symbol"]) != k]
                removed.append(_removed_rec(hit[0]["symbol"], iso, now, _R_DISMISSED))
            if (k, iso) not in {(CO.fold(r["symbol"]), r.get("session")) for r in dismissed}:
                dismissed.append({"symbol": sym, "session": iso, "at": now, "via": C.EODPOT_VIA})
            elif not hit:
                return _answer(state, sym)                      # already recorded for S, nothing to remove — no write
            new = {"entries": entries, "removed": [r for r in removed if r.get("session") in win],
                   "dismissed": [r for r in dismissed if r.get("session") in near]}
            if AUTO._cas(cs["list"], doc, dict(new, updated_at=now, by=by if isinstance(by, str) else None),
                         doc_id=C.EODPOT_DOC_ID):
                return _answer(state, sym)
        log.warning("gajjala watch 🌙: dismiss %s lost the compare-and-set %d times", sym, _CAS_TRIES)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌙: dismiss %s failed: %s", sym, type(exc).__name__)
    return _answer(error, sym)


# ── the payload's pieces (be-wire calls them) ─────────────────────────────────────────────────────────────────────
def read(cs, session) -> tuple:
    """(state, entries of S (house spelling), judged[B] | None, B ISO | None) — ("off", [], None, None) when off;
    ("unreadable", [], None, None) on a fault or an unreadable session. Never raises."""
    if not _on():
        return _ST_OFF, [], None, None
    try:
        s = _as_date(session)
        if s is None:
            return _ST_UNREADABLE, [], None, None
        doc = read_doc(cs)
        if doc is None:
            return _ST_UNREADABLE, [], None, None
        b_iso = _prev_market_day(s).isoformat()
        es = [dict(e, symbol=CO.house(e["symbol"])) for e in entries_of(doc, s)]
        return _ST_OK, es, _EW()._judged(doc).get(b_iso), b_iso
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌙: read failed: %s", type(exc).__name__)
        return _ST_UNREADABLE, [], None, None


def _md(iso) -> str:
    from . import payload as PL
    d = _as_date(iso)
    return d.strftime("%m-%d") if d is not None else PL.AUTO_NO_WORD


def _steps_text(entry) -> str:
    from chart_maps.gajjala import stages as SG
    from . import payload as PL
    parts = []
    for s in entry.get("steps") if isinstance(entry.get("steps"), list) else []:
        if not isinstance(s, dict) or s.get("stage") not in SG.STAGE_WORDS:
            continue
        clock = SG.clock_of(s.get("at_et"))
        parts.append(f"{SG.STAGE_WORDS[s['stage']]} {clock}" if clock else SG.STAGE_WORDS[s["stage"]])
    return SG.STEP_SEP.join(parts) if parts else PL.AUTO_NO_WORD


def item(entry) -> Optional[dict]:
    """One 🌙 card — {symbol, setup, emoji, label, kind, live, trigger, stop, at_et, text, url}; every word from a
    C.EODPOT_* constant. `trigger` / `stop` are numbers ONLY when printed (`shows_levels`) [C2]. None without a
    symbol."""
    from chart_maps.gajjala import ledger as LG
    from chart_maps.gajjala import potential as PT
    from chart_maps.gajjala import stages as SG
    from chart_maps.gajjala import tab as GT
    from . import newpot as NP
    from . import payload as PL
    if not isinstance(entry, dict) or not _str(entry.get("symbol")):
        return None
    sym = CO.house(entry["symbol"])
    setup = entry.get("setup") if isinstance(entry.get("setup"), str) else None
    kind = entry.get("kind") if isinstance(entry.get("kind"), str) else None
    live = entry.get("live") is True
    at = SG.clock_of(entry.get("at_et"))
    md = _md(entry.get("base_date"))
    trig, stop = LG._num(entry.get("trigger")), LG._num(entry.get("stop"))
    printed = live and shows_levels(kind, entry.get("plan")) and trig is not None and stop is not None
    if printed:
        text = C.EODPOT_TEXT_LEVELS.format(glyph=C.EODPOT_GLYPH, md=md, at=at or PL.AUTO_NO_WORD,
                                           trigger=GT._px(trig), stop=GT._px(stop),
                                           state=PT.KIND_LABEL.get(kind, kind))
    elif live:
        text = C.EODPOT_TEXT_STATE.format(glyph=C.EODPOT_GLYPH, md=md, at=at or PL.AUTO_NO_WORD,
                                          state=PT.KIND_LABEL.get(kind, kind) if kind else PL.AUTO_NO_WORD)
    else:
        text = C.EODPOT_TEXT_GONE.format(glyph=C.EODPOT_GLYPH, md=md, steps=_steps_text(entry))
    emoji, label = NP._meta().get(setup, (None, None))
    url = entry.get("url") if isinstance(entry.get("url"), str) and entry.get("url") else None
    return {"symbol": sym, "setup": setup, "emoji": emoji, "label": label, "kind": kind, "live": live,
            "trigger": trig if printed else None, "stop": stop if printed else None, "at_et": at, "text": text,
            "url": url}


def tag_block(entry) -> Optional[dict]:
    """The row chip — {text "🌙 MM-DD", title (the card text), live}; None without a symbol."""
    it = item(entry)
    if it is None:
        return None
    return {"text": C.EODPOT_CHIP_TEXT.format(glyph=C.EODPOT_GLYPH, md=_md(entry.get("base_date"))),
            "title": it["text"], "live": it["live"]}


def _skipped_text(judged, base_iso) -> Optional[str]:
    from chart_maps.gajjala import tab as GT
    sk = judged.get("skipped") if isinstance(judged, dict) and isinstance(judged.get("skipped"), dict) else {}
    floor = judged.get("floor") if isinstance(judged, dict) else None
    floor = floor if isinstance(floor, (int, float)) and not isinstance(floor, bool) else _floor()
    parts = []
    for k in C.EODPOT_SKIP_KEYS:
        names = [n for n in (sk.get(k) if isinstance(sk.get(k), list) else []) if _str(n)]
        if not names:
            continue
        if k == _SK_UNDER_FLOOR and floor is None:
            continue
        parts.append(C.EODPOT_SKIPPED_PART[k].format(names=", ".join(names), icon=GT.BROKER_FLAG_ICON,
                                                     floor=int(floor) if floor is not None else 0))
    if not parts:
        return None
    return C.EODPOT_SKIPPED_TEXT.format(md=_md(base_iso), parts=" · ".join(parts))


def board_block(state, entries: list, judged: Optional[dict], base_iso: Optional[str]) -> Optional[dict]:
    """The board's `eodpot` block — None when off, or ok with B not judged and no entry; {state "unreadable", text}
    on a fault; else {state "ok", base, lead, title, n, items, skipped_text}. A judged session with 0 entries serves
    `items: []` (the strip draws nothing; the ⓘ fold says who was left out)."""
    if state == _ST_OFF:
        return None
    if state != _ST_OK:
        return {"state": _ST_UNREADABLE, "text": C.EODPOT_UNREADABLE_TEXT}
    items = [it for it in (item(e) for e in entries or []) if it is not None]
    judged = judged if isinstance(judged, dict) else None
    if judged is None and not items:
        return None
    return {"state": _ST_OK, "base": _iso(base_iso) or None, "lead": C.EODPOT_GLYPH,
            "title": C.SECTION_TEXT.format(title=C.EODPOT_TITLE, n=len(items)), "n": len(items), "items": items,
            "skipped_text": _skipped_text(judged, base_iso) if judged is not None else None}


def rules_line() -> str:
    """The ⓘ line — every word from C.EODPOT_* at CALL time."""
    from chart_maps.gajjala import tab as GT
    floor = _floor()
    return C.EODPOT_RULE.format(
        glyph=C.EODPOT_GLYPH, reading=C.EODPOT_READING_WORDS[_reading(C.EODPOT_READING)],
        floor=C.EODPOT_RULE_FLOOR.format(floor=int(floor)) if floor is not None else "",
        icon=GT.BROKER_FLAG_ICON, si=C.EODPOT_RULE_SI if C.EODPOT_SKIP_SI_SSR else "",
        seats=C.EODPOT_RULE_SEATS if C.EOD_ON and C.EOD_KINDS[2] in C.EOD_KINDS_ON else "")


__all__ = ["keep_window", "own_path", "cut_kind", "was_potential", "qualifies", "close_at", "levels_of",
           "shows_levels", "candidates", "select", "judge", "read_doc", "entries_of", "merge", "step", "dismiss",
           "read", "item", "tag_block", "board_block", "rules_line"]
