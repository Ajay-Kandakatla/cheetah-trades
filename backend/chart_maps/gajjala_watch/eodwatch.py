"""🌆 End-of-session names → 🤖 seats on the 👀 Watch — the ONE engine (2026-11-30, spec onwatch rev 2 §3.2–3.3, WP-A).

Ajay 2026-11-30 evening, verbatim: "From toda, I would like you to add EOD high demand ones in to watch list... Which has
a very good price acction at the end of session, Like AEHL was yesterday.." · "Over night it pumped, I need similar ones
to my watch list in the monring" · then "Don't add it as a separate tab but bake them in to watch list.. Its just a
criteraia..". His answers: "Top 10% and also stable going in to morning. Like VCP intacts and Horizontal fades and
reversal Squeezes intact should be considered" · "Include both" · "2 sessions".

WHAT. ONE more 🤖 seat criterion — no section key, no tab, no list block, no cron line. At the first 👀 loop minute of
session S, `step` judges the previous market session B (`tab._prev_market_day(S)`) ONCE, from Gajjala's STORED docs:
  * "demand" — the K10 🌙 rows of B's LAST after-hours pass (`last_ah_pass`: tape_session == C.EOD_PASS_TAPE), read
               through THE reader `tab.postmarket_rows` (never the newest pass: on the 11-27 half day it was "closed"
               with rows [] and AEHL was lost);
  * "top"    — the top C.EOD_TOP_PCT % of B's Gajjala scanner names (`runners.read_day`) by the LAST after-hours
               5-minute close vs B's regular close (`post_read`: the window clock is `alerts._closes`, never the bar `s`
               labels — they ignore half days), still strictly above C.EOD_MIN_PCT;
  * "intact" — a 🧠 tracker doc of B of C.EOD_INTACT_SETUPS still a potential at the end (`newpot.live_kind`), minus
               the ADDED ⛔🔒 names (`auto._si_ssr_adds`).
Seated FOR S and kept C.EOD_KEEP_SESSIONS sessions (`keep_window`, the `allrules.keep_window` rule); a session that
qualifies again restarts the count. His names never seat; a 🚫 name never seats and leaves at the next minute; his ×
blocks the name for that session and the next (`blocked`). Up to C.EOD_MAX_SEATS a judged session, BESIDE the 🤖 18.

THE DOC `{_id: C.EOD_DOC_ID}` (the SIXTH doc of C.COLL_LIST): entries / removed / dismissed / judged. Every read is a
FULL read (no projection — a light read would `$set` away the removal history, critique C7); every write is ONE
`auto._cas` of whole arrays recomputed from that full doc, up to `_CAS_TRIES` re-reads. Every stamp is the caller's
`now`. A read fault writes nothing and the session is judged again next minute.

Display only: never a push, alert, gate, trigger, bar fetch or snapshot. UNMEASURED — the 11-17 study read this family as
NO edge for a morning list (the ⓘ caution, `rules_line`).
"""
from __future__ import annotations

import copy
import logging
import string
from datetime import date, datetime, timezone
from decimal import ROUND_CEILING, Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC

from . import colls as CO
from . import constants as C

log = logging.getLogger("chart_maps.gajjala_watch.eodwatch")
ET = ZoneInfo("America/New_York")

# the constant tuples, unpacked by position (a test pins every name to its tuple) — never retyped words
_DEMAND, _TOP, _INTACT = C.EOD_KINDS
_R_DISMISSED, _R_NOT_ELIGIBLE, _R_AGED = C.EOD_REASONS
(_SK_YOURS, _SK_NOT_ELIGIBLE, _SK_DISMISSED, _SK_SI_SSR, _SK_FULL, _SK_NO_CLOSE, _SK_NO_POST, _SK_UNDER_TOP,
 _SK_NOT_UP) = C.EOD_SKIP_KEYS
_OFF, _LIST_UNREADABLE, _BROKER_UNREADABLE, _BOARDS_UNREADABLE, _WRITE_FAILED = C.EOD_STEP_REASONS
_ST_OK, _ST_UNREADABLE, _ST_OFF = C.EOD_STATES
_SRC_READS, _SRC_K10 = "reads", "k10"
_VIA = "eod"


class _Unreadable(Exception):
    """A judge read faulted — the step writes nothing and judges again next minute."""


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _on() -> bool:
    """C.EOD_ON and the Watch switch (`colls.enabled`: C.ENABLED + the env), read at call time."""
    return bool(C.EOD_ON) and CO.enabled()


def _as_date(session) -> Optional[date]:
    if isinstance(session, datetime):
        return session.date()
    if isinstance(session, date):
        return session
    try:
        return date.fromisoformat(str(session or "")[:10])
    except ValueError:
        return None


def _iso(session) -> str:
    d = _as_date(session)
    return d.isoformat() if d is not None else ""


def _u(t) -> Optional[datetime]:
    """A stamp as aware UTC cut to the millisecond (what Mongo keeps) — a stored stamp compares equal to the one it was
    written from. Naive = UTC (Mongo's). Anything but a datetime → None."""
    t = CO.stamp_utc(t)
    return t.replace(microsecond=t.microsecond // 1000 * 1000) if t is not None else None


def _now(now) -> datetime:
    t = _u(now) if now is not None else None
    return t if t is not None else _u(datetime.now(timezone.utc))


def _num(x) -> Optional[float]:
    from chart_maps.gajjala import potential as PT             # lazy: the ONE finite-number rule (NaN never served)
    return PT._num(x)


def _et_of(t) -> Optional[datetime]:
    u = CO.stamp_utc(t)
    return u.astimezone(ET) if u is not None else None


def _hhmm_et(t) -> Optional[str]:
    e = _et_of(t)
    return e.strftime("%H:%M") if e is not None else None


def _prev_market_day(d: date) -> date:
    from chart_maps.gajjala import tab as GT                   # lazy: the house calendar
    return GT._prev_market_day(d)


def _str(x) -> Optional[str]:
    return x if isinstance(x, str) and x.strip() else None


# ── PURE ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def keep_window(session) -> list:
    """The last C.EOD_KEEP_SESSIONS market sessions, `session` included, oldest first — `context.history_window(
    next_market_day(session), N)` (the `allrules.keep_window` rule). [] when the session is unreadable."""
    d = _as_date(session)
    if d is None:
        return []
    from catalysts.medical.reaction import next_market_day     # lazy: the house calendar
    from chart_maps.gajjala import context as CX
    return list(CX.history_window(next_market_day(d), C.EOD_KEEP_SESSIONS))


def _window_isos(session) -> set:
    return {d.isoformat() for d in keep_window(session)}


def _entries(doc) -> list:
    """Deep copies of the doc's entries (dicts with a non-blank str symbol and a str session), stamps as aware UTC (ms)
    so an unchanged doc compares equal. Stored order."""
    out = []
    for e in (doc.get("entries") if isinstance(doc, dict) else None) or []:
        if not (isinstance(e, dict) and _str(e.get("symbol")) and isinstance(e.get("session"), str)):
            continue
        e = copy.deepcopy(e)
        if "seated_at" in e:
            e["seated_at"] = _u(e["seated_at"])
        out.append(e)
    return out


def _pairs(doc, key: str) -> list:
    out = []
    for r in (doc.get(key) if isinstance(doc, dict) else None) or []:
        if isinstance(r, dict) and _str(r.get("symbol")):
            r = copy.deepcopy(r)
            if "at" in r:
                r["at"] = _u(r["at"])
            out.append(r)
    return out


def _judged(doc) -> dict:
    raw = doc.get("judged") if isinstance(doc, dict) else None
    out: dict = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        if isinstance(k, str) and isinstance(v, dict):
            v = copy.deepcopy(v)
            if "at" in v:
                v["at"] = _u(v["at"])
            out[k] = v
    return out


def entries_in_window(doc, session) -> list:
    """The entries whose `session` is inside `keep_window(session)` — ONE per fold (the newest `session` wins), in
    stored order."""
    win = _window_isos(session)
    best: dict = {}
    es = [e for e in _entries(doc) if e["session"] in win]
    for i, e in enumerate(es):
        k = CO.fold(e["symbol"])
        if k not in best or e["session"] > es[best[k]]["session"]:
            best[k] = i
    keep = set(best.values())
    return [e for i, e in enumerate(es) if i in keep]


def blocked(doc, seat_iso) -> set:
    """{FOLD} of his × pairs (`dismissed`) whose session is the seat session S or the market session before it — a × on
    session X holds for X and the next session (HIS CALL #11)."""
    d = _as_date(seat_iso)
    if d is None:
        return set()
    near = {d.isoformat(), _prev_market_day(d).isoformat()}
    return {CO.fold(r["symbol"]) for r in _pairs(doc, "dismissed") if r.get("session") in near}


def post_read(scan_doc, read_doc, day) -> tuple:
    """(post, None) | (None, "no_close" | "no_post") — one name's end of session on `day` from its STORED 5-minute bars.
    The window clock is `alerts._closes(day)` → (regular close, extended close) — never the bars' `s` labels (they
    ignore half days: on 11-27 the 13:05–16:00 bars carry `s` None). `pre` = bars labelled at or before the close,
    `post` = after it up to the extended close (bars are RIGHT-labelled). The close = `runners.basis_of(scan_doc, pre)`
    (`last.day_c` once the tape says after hours, else the last regular bar at or before the close label).
    post = {close, close_et, price (the LAST post close), last_et (its label), pct, high_pct} — `runners._pct`."""
    from chart_maps.gajjala.alerts import _closes
    from . import runners as RN
    d = _as_date(day)
    if d is None:
        return None, _SK_NO_CLOSE
    close_t, ext_t = _closes(d)
    ch, eh = close_t.strftime("%H:%M"), ext_t.strftime("%H:%M")
    bars = RN.bars_of(read_doc, d.isoformat())
    pre = [b for b in bars if b["t"][11:16] <= ch]
    post = [b for b in bars if ch < b["t"][11:16] <= eh]
    close = RN.basis_of(scan_doc, pre)
    if close is None:
        return None, _SK_NO_CLOSE
    if not post:
        return None, _SK_NO_POST
    price = float(post[-1]["c"])
    pct = RN._pct(price, close)
    if pct is None:
        return None, _SK_NO_POST
    return {"close": close, "close_et": ch, "price": price, "last_et": post[-1]["t"][11:16], "pct": pct,
            "high_pct": RN._pct(max(float(b["h"]) for b in post), close)}, None


def top_k(n) -> int:
    """k = ceil(n × C.EOD_TOP_PCT / 100) on Decimals (his "Top 10%": 65 → 7, 40 → 4); 0 for n 0 (or junk)."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return 0
    if n <= 0:
        return 0
    q = Decimal(n) * Decimal(str(C.EOD_TOP_PCT)) / Decimal(100)
    return int(q.to_integral_value(rounding=ROUND_CEILING))


def top_names(posts: dict) -> tuple:
    """({FOLD: {rank, n, k}}, skipped {not_up, under_top}) — `posts` {SYM: post} ranked by (−pct, SYM); n = len(posts).
    Each of the first k with pct > C.EOD_MIN_PCT is picked, else "not_up"; beyond k → "under_top"."""
    good = {s: p for s, p in (posts or {}).items() if isinstance(p, dict) and _num(p.get("pct")) is not None}
    n = len(good)
    k = top_k(n)
    order = sorted(good, key=lambda s: (-_num(good[s]["pct"]), s))
    picked: dict = {}
    skipped = {_SK_NOT_UP: 0, _SK_UNDER_TOP: 0}
    for i, s in enumerate(order):
        if i >= k:
            skipped[_SK_UNDER_TOP] += 1
        elif _num(good[s]["pct"]) > C.EOD_MIN_PCT:
            picked[CO.fold(s)] = {"rank": i + 1, "n": n, "k": k}
        else:
            skipped[_SK_NOT_UP] += 1
    return picked, skipped


def _cut(posts: dict) -> Optional[float]:
    """The k-th name's pct (the "top" line of the session); None when k is 0."""
    good = {s: p for s, p in (posts or {}).items() if isinstance(p, dict) and _num(p.get("pct")) is not None}
    k = top_k(len(good))
    if not k:
        return None
    return sorted((_num(p["pct"]) for p in good.values()), reverse=True)[k - 1]


def intact_names(tdocs_by_src) -> tuple:
    """({FOLD: [setup, GC.SETUPS order]}, n_si_ssr) — the 🧠 tracker docs of C.EOD_INTACT_SETUPS whose LAST state_path
    step is still a potential (`newpot.live_kind`), across every read source; an ADDED ⛔🔒 name (`auto._si_ssr_adds`)
    never seats — counted in n_si_ssr (distinct names)."""
    from . import auto as AUTO
    from . import newpot as NP
    adds = AUTO._si_ssr_adds(None, tdocs_by_src if isinstance(tdocs_by_src, dict) else {})
    out: dict = {}
    si: set = set()
    for docs in (tdocs_by_src.values() if isinstance(tdocs_by_src, dict) else ()):
        for d in docs or []:
            if not isinstance(d, dict):
                continue
            sym, setup = _str(d.get("symbol")), d.get("setup")
            if sym is None or setup not in C.EOD_INTACT_SETUPS or NP.live_kind(d) is None:
                continue
            k = CO.fold(sym)
            if k in adds:
                si.add(k)
                continue
            out.setdefault(k, set()).add(setup)
    return {k: sorted(v, key=AUTO._setup_rank) for k, v in out.items()}, len(si)


def _pass_et(pass_doc) -> Optional[str]:
    """The pass's ET clock: its `at` stamp, else the "{date}|{HH:MM}" id."""
    if not isinstance(pass_doc, dict):
        return None
    at = _hhmm_et(pass_doc.get("at"))
    if at is not None:
        return at
    pid = pass_doc.get("_id")
    return pid[11:16] if isinstance(pid, str) and len(pid) >= 16 else None


def candidates(base, scan_by, reads_by, pass_doc, tdocs_by_src) -> tuple:
    """({FOLD: cand}, stats) for base session B — only the kinds in C.EOD_KINDS_ON:
      * "demand" = `tab.postmarket_rows(pass_doc)[0]` — THE reader, on the LAST after-hours pass;
      * "top"    = `top_names` over `post_read` of every scanner name ("no_close" / "no_post" counted);
      * "intact" = `intact_names` ("si_ssr" counted).
    A cand's pct / price / close / last_et come from its `post_read` (src "reads") when there is one, else from its K10
    row (`ah_gain_pct`, `price`, `reg_close`, the pass clock — src "k10"); an intact name with neither → pct None."""
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala.alerts import _closes
    b = _as_date(base)
    b_iso = b.isoformat() if b is not None else ""
    on = [k for k in C.EOD_KINDS if k in C.EOD_KINDS_ON]
    skipped = {k: 0 for k in C.EOD_SKIP_KEYS}
    posts: dict = {}
    misses: dict = {}
    for sym, sd in (scan_by or {}).items():
        p, why = post_read(sd, (reads_by or {}).get(sym), b)
        if p is None:
            misses[why] = misses.get(why, 0) + 1
        else:
            posts[sym] = p
    picked, tsk = top_names(posts)
    n, k = len(posts), top_k(len(posts))
    rows = GT.postmarket_rows(pass_doc)[0] if isinstance(pass_doc, dict) else []
    pass_et = _pass_et(pass_doc)
    intact, n_si = intact_names(tdocs_by_src)
    close_et = _closes(b)[0].strftime("%H:%M") if b is not None else None
    post_by = {CO.fold(s): p for s, p in posts.items()}
    sym_by = {CO.fold(s): s for s in posts}
    cands: dict = {}
    k10_by: dict = {}

    def _cand(key: str, sym: str) -> dict:
        if key not in cands:
            cands[key] = {"symbol": CO.house(sym), "base_date": b_iso, "kinds": [], "setups": [], "pct": None,
                          "price": None, "close": None, "close_et": None, "last_et": None, "src": None,
                          "rank": None, "n": None, "k": None, "k10": None}
        return cands[key]

    if _DEMAND in on:
        for r in rows:
            sym = _str(r.get("symbol"))
            if sym is None:
                continue
            key = CO.fold(sym)
            c = _cand(key, sym)
            if _DEMAND not in c["kinds"]:
                c["kinds"].append(_DEMAND)
            c["k10"] = {"close_pos": _num(r.get("close_pos")), "ah_volume": _num(r.get("ah_volume")),
                        "ah_gain_pct": _num(r.get("ah_gain_pct")), "pass_et": pass_et}
            k10_by[key] = r
    if _TOP in on:
        for why, cnt in misses.items():
            skipped[why] += cnt
        for key_, cnt in tsk.items():
            skipped[key_] += cnt
        for key, t in picked.items():
            c = _cand(key, sym_by.get(key, key))
            c["kinds"].append(_TOP)
            c.update(rank=t["rank"], n=t["n"], k=t["k"])
    if _INTACT in on:
        skipped[_SK_SI_SSR] += n_si
        for key, setups in intact.items():
            c = _cand(key, sym_by.get(key, key))
            c["kinds"].append(_INTACT)
            c["setups"] = list(setups)
    for key, c in cands.items():
        c["kinds"] = [x for x in C.EOD_KINDS if x in c["kinds"]]
        p = post_by.get(key)
        if p is not None:
            c.update(pct=p["pct"], price=p["price"], close=p["close"], close_et=p["close_et"], last_et=p["last_et"],
                     src=_SRC_READS)
        elif key in k10_by:
            r = k10_by[key]
            c.update(pct=_num(r.get("ah_gain_pct")), price=_num(r.get("price")), close=_num(r.get("reg_close")),
                     close_et=close_et, last_et=pass_et, src=_SRC_K10)
    stats = {"n": n, "k": k, "cut": _cut(posts), "demand_pass_et": pass_et,
             "n_demand": len(k10_by) if _DEMAND in on else 0, "n_top": len(picked) if _TOP in on else 0,
             "n_intact": len(intact) if _INTACT in on else 0, "skipped": skipped}
    return cands, stats


def select(cands: dict, *, manual_k, bk, blocked_k, cap) -> tuple:
    """(seated [cand], skipped) — his names → "yours", 🚫 → "not_eligible", his × → "dismissed"; the rest ordered
    (pct is None, −pct, symbol); beyond `cap` → "full"."""
    skipped = {k: 0 for k in C.EOD_SKIP_KEYS}
    manual_k, bk, blocked_k = set(manual_k or ()), set(bk or ()), set(blocked_k or ())
    ok = []
    for key, c in (cands or {}).items():
        if key in manual_k:
            skipped[_SK_YOURS] += 1
        elif key in bk:
            skipped[_SK_NOT_ELIGIBLE] += 1
        elif key in blocked_k:
            skipped[_SK_DISMISSED] += 1
        else:
            ok.append(c)
    ok.sort(key=lambda c: (_num(c.get("pct")) is None, -(_num(c.get("pct")) or 0.0), c["symbol"]))
    cap = max(0, int(cap))
    skipped[_SK_FULL] = max(0, len(ok) - cap)
    return ok[:cap], skipped


def _removed_rec(sym, session_iso, now, reason, text=None) -> dict:
    return {"symbol": sym, "session": session_iso, "at": now, "reason": reason, "text": text}


def merge(entries: list, seat_iso, seated: list, now) -> tuple:
    """(entries, aged) — entries outside `keep_window(S)` leave as removed "aged"; an entry of a re-seated fold is
    REPLACED (a new qualifying session restarts the count); the new S entries are appended in `seated` order."""
    s_iso = _iso(seat_iso)
    win = _window_isos(s_iso)
    now = _u(now)
    new_k = {CO.fold(c["symbol"]) for c in seated or []}
    kept, aged = [], []
    for e in entries or []:
        if CO.fold(e["symbol"]) in new_k:
            continue
        if e.get("session") not in win:
            aged.append(_removed_rec(e["symbol"], s_iso, now, _R_AGED))
            continue
        kept.append(e)
    for c in seated or []:
        kept.append(dict(copy.deepcopy(c), session=s_iso, seated_at=now, seated_et=_hhmm_et(now)))
    return kept, aged


# ── I/O (never raise; every fault → no write) ─────────────────────────────────────────────────────────────────────
def read_doc(cs) -> Optional[dict]:
    """The FULL eod doc (no projection — critique C7) — {} when missing; None on a fault. Never raises."""
    c = cs.get("list") if isinstance(cs, dict) else None
    if c is None:
        return None
    try:
        d = c.find_one({"_id": C.EOD_DOC_ID})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌆: eod doc unreadable: %s", type(exc).__name__)
        return None
    return d if isinstance(d, dict) else {}


def last_ah_pass(st, base_iso: str) -> Optional[dict]:
    """B's LAST after-hours pass doc (tape_session == C.EOD_PASS_TAPE, carrying `postmarket`; never a pointer doc) —
    ONE projected find, newest `at` first, limit 1. None when none is on file (the demand group is then empty). RAISES
    on a fault (no handle, or the find raised)."""
    from chart_maps.gajjala import store as ST
    c = st.coll(ST.PASSES) if st is not None else None
    if c is None:
        raise LookupError("no passes handle")
    q = {"date": base_iso, "tape_session": C.EOD_PASS_TAPE, "postmarket": {"$exists": True},
         "pointer": {"$exists": False}, "_id": {"$nin": [ST.LATEST_ID, ST.LATEST_CRON_ID]}}
    docs = list(c.find(q, C.EOD_PASS_FIELDS).sort("at", -1).limit(1))
    return docs[0] if docs and isinstance(docs[0], dict) else None


def judge(seat, *, stores) -> tuple:
    """(cands, stats) of B = `tab._prev_market_day(S)` — ONE `runners.read_day` (1 scan + 1 reads find), ONE
    `last_ah_pass`, ONE `auto._tracker_docs` per `auto.read_sources()`. Any raise / a None tracker set → `_Unreadable`."""
    from chart_maps.gajjala import variant as V
    from . import auto as AUTO
    from . import runners as RN
    s = _as_date(seat)
    if s is None:
        raise _Unreadable("session")
    b = _prev_market_day(s)
    b_iso = b.isoformat()
    stores = stores if isinstance(stores, dict) else {}
    st = stores.get(V.GG5.key)
    try:
        scan_by, reads_by = RN.read_day(st, b_iso)
        pass_doc = last_ah_pass(st, b_iso)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌆: the end-of-session read failed: %s", type(exc).__name__)
        raise _Unreadable(type(exc).__name__) from exc
    tdocs = {k: AUTO._tracker_docs(stores.get(k), b_iso, C.EOD_TRACKER_FIELDS) for k in AUTO.read_sources()}
    if any(v is None for v in tdocs.values()):
        raise _Unreadable("trackers")
    return candidates(b, scan_by, reads_by, pass_doc, tdocs)


def _served(doc, s_iso: str, manual_k, bk) -> list:
    out = []
    for e in entries_in_window(doc, s_iso):
        k = CO.fold(e["symbol"])
        if k not in manual_k and k not in bk:
            out.append(CO.house(e["symbol"]))
    return out


def _early(reason, symbols=None) -> dict:
    syms = list(symbols or [])
    return {"symbols": syms, "n": len(syms), "judged": None, "seated": [], "removed": [], "reason": reason,
            "changed": False}


def _compute(doc, now, s_iso: str, b_iso: str, picked, manual_k, bk) -> tuple:
    from chart_maps.gajjala import tab as GT                   # the 🚫 word (auto.py / allrules.py use it too)
    entries, removed = _entries(doc), _pairs(doc, "removed")
    dismissed, judged = _pairs(doc, "dismissed"), _judged(doc)
    stored = copy.deepcopy((entries, removed, dismissed, judged))
    seated: list = []
    judged_now = None
    if picked is not None and b_iso not in judged:
        cands, stats = picked
        seated, sk = select(cands, manual_k=manual_k, bk=bk, blocked_k=blocked(doc, s_iso), cap=C.EOD_MAX_SEATS)
        skipped = {k: int(stats["skipped"].get(k, 0)) + int(sk.get(k, 0)) for k in C.EOD_SKIP_KEYS}
        judged[b_iso] = {"at": now, "n": stats["n"], "k": stats["k"], "cut": stats["cut"],
                         "demand_pass_et": stats["demand_pass_et"], "n_demand": stats["n_demand"],
                         "n_top": stats["n_top"], "n_intact": stats["n_intact"], "n_seated": len(seated),
                         "skipped": skipped}
        judged_now = b_iso
    entries, gone = merge(entries, s_iso, seated, now)
    if C.AUTO_NOT_ELIGIBLE_REMOVES and bk:
        kept = []
        for e in entries:
            if CO.fold(e["symbol"]) in bk:
                gone.append(_removed_rec(e["symbol"], s_iso, now, _R_NOT_ELIGIBLE, GT.BROKER_FLAG_TEXT))
            else:
                kept.append(e)
        entries = kept
    win = _window_isos(s_iso)
    d = _as_date(s_iso)
    near = {s_iso, _prev_market_day(d).isoformat()} if d is not None else set()
    removed = [r for r in removed + gone if r.get("session") in win]
    dismissed = [r for r in dismissed if r.get("session") in near]
    judged = {k: v for k, v in judged.items() if k in win}
    new = {"entries": entries, "removed": removed, "dismissed": dismissed, "judged": judged}
    syms = _served(new, s_iso, manual_k, bk)
    res = {"symbols": syms, "n": len(syms), "judged": judged_now, "seated": [c["symbol"] for c in seated],
           "removed": [r["symbol"] for r in gone], "reason": None,
           "changed": (entries, removed, dismissed, judged) != stored}
    return res, new


def step(now, session, *, db=None, manual, dry: bool = False, stores: Optional[dict] = None) -> dict:
    """THE minute step (spec §3.3) -> {symbols (served − his − 🚫), n, judged (B ISO when judged this minute, else
    None), seated, removed, reason, changed[, writes]}. In order: off → no read at all; the FULL doc (a fault →
    "list_unreadable"); the 🚫 gate (a fault → "broker_unreadable", nothing judged, nothing written); B not judged yet →
    `judge` (a fault → "boards_unreadable", no write — judged again next minute) → `select` → `merge` → `judged[B]`;
    🚫 entries leave ("not_eligible"); prune; ONE compare-and-set when changed (dry → `writes`, nothing written)."""
    if not _on():
        return _early(_OFF)
    from . import auto as AUTO
    from .store import _CAS_TRIES
    now = _now(now)
    s = _as_date(session)
    cs = CO.colls(db)
    doc = read_doc(cs)
    if doc is None or s is None or not isinstance(manual, (list, tuple)):
        return _early(_LIST_UNREADABLE)
    s_iso = s.isoformat()
    manual_k = {CO.fold(m) for m in manual if _str(m)}
    stores = stores if stores is not None else AUTO._default_stores()
    bk, bfault = AUTO.broker_gate(stores)
    if bfault:
        return _early(_BROKER_UNREADABLE, _served(doc, s_iso, manual_k, frozenset()))
    b_iso = _prev_market_day(s).isoformat()
    picked = None
    if b_iso not in _judged(doc):
        try:
            picked = judge(s, stores=stores)
        except _Unreadable:
            return _early(_BOARDS_UNREADABLE, _served(doc, s_iso, manual_k, bk))
    res: dict = {}
    for _ in range(_CAS_TRIES):
        res, new = _compute(doc, now, s_iso, b_iso, picked, manual_k, bk)
        if dry:
            res["writes"] = new
            return res
        if not res["changed"]:
            return res
        try:
            if AUTO._cas(cs["list"], doc, dict(new, updated_at=now, by=AUTO.BY_LOOP), doc_id=C.EOD_DOC_ID):
                return res
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala watch 🌆: eod write failed: %s", type(exc).__name__)
            break
        doc = read_doc(cs)
        if doc is None:
            break
    log.warning("gajjala watch 🌆: the eod write did not land")
    after = read_doc(cs)
    return _early(_WRITE_FAILED, _served(after, s_iso, manual_k, bk) if after else [])


def current_symbols(cs, session) -> list:
    """House spellings of `entries_in_window` (stored order); off, a fault or nothing → []."""
    if not _on():
        return []
    doc = read_doc(cs)
    if not doc:
        return []
    return [CO.house(e["symbol"]) for e in entries_in_window(doc, session)]


def dismiss(symbol, *, by, db=None, now=None) -> dict:
    """His × (api.py DELETE): removes EVERY entry of the fold (removed "dismissed") and records (symbol, today's
    session, via "eod") — the name is not seated again for that session or the next (`blocked`). -> {state ∈
    auto.STATES_DISMISS, symbols (his), symbol, text} (`auto._dismiss_answer`). A non-ticker → "absent" without a read.
    Never raises (a fault → "error")."""
    from . import auto as AUTO
    from . import build as BLD
    from .store import _CAS_TRIES, normalize
    sym = normalize(symbol)
    if sym is None:
        return AUTO._dismiss_answer(AUTO.STATES_DISMISS[1], None, db)
    try:
        now = _now(now)
        cs = CO.colls(db)
        if cs is None:
            return AUTO._dismiss_answer(AUTO.STATES_DISMISS[2], sym, db)
        iso = BLD.session_of(now)[0].isoformat()
        win = _window_isos(iso)
        near = {iso, _prev_market_day(date.fromisoformat(iso)).isoformat()}
        k = CO.fold(sym)
        for _ in range(_CAS_TRIES):
            doc = read_doc(cs)
            if doc is None:
                return AUTO._dismiss_answer(AUTO.STATES_DISMISS[2], sym, db)
            entries, removed, dismissed = _entries(doc), _pairs(doc, "removed"), _pairs(doc, "dismissed")
            hit = [e for e in entries if CO.fold(e["symbol"]) == k]
            state = AUTO.STATES_DISMISS[0] if hit else AUTO.STATES_DISMISS[1]
            if hit:
                entries = [e for e in entries if CO.fold(e["symbol"]) != k]
                removed.append(_removed_rec(hit[0]["symbol"], iso, now, _R_DISMISSED,
                                            AUTO._words().AUTO_DISMISSED_TEXT))
            if (k, iso) not in {(CO.fold(r["symbol"]), r.get("session")) for r in dismissed}:
                dismissed.append({"symbol": sym, "session": iso, "at": now, "via": _VIA})
            elif not hit:
                return AUTO._dismiss_answer(state, sym, db)     # already blocked this session — nothing to write
            new = {"entries": entries, "removed": [r for r in removed if r.get("session") in win],
                   "dismissed": [r for r in dismissed if r.get("session") in near]}
            if AUTO._cas(cs["list"], doc, dict(new, updated_at=now, by=by if isinstance(by, str) else None),
                         doc_id=C.EOD_DOC_ID):
                return AUTO._dismiss_answer(state, sym, db)
        log.warning("gajjala watch 🌆: dismiss %s lost the compare-and-set %d times", sym, _CAS_TRIES)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala watch 🌆: dismiss %s failed: %s", sym, type(exc).__name__)
    return AUTO._dismiss_answer(AUTO.STATES_DISMISS[2], sym, db)


# ── the payload's pieces (WP-B calls them) ───────────────────────────────────────────────────────────────────────
def read(cs, taken, session) -> tuple:
    """(state, entries in window, house spelling) — ("off", []) when off, ("unreadable", []) on a fault; folds in
    `taken` (his / 🤖 names already on the board) are dropped. Never raises."""
    if not _on():
        return _ST_OFF, []
    doc = read_doc(cs)
    if doc is None:
        return _ST_UNREADABLE, []
    tk = {CO.fold(x) for x in taken or [] if _str(x)}
    return _ST_OK, [dict(e, symbol=CO.house(e["symbol"])) for e in entries_in_window(doc, session)
                    if CO.fold(e["symbol"]) not in tk]


def _setup_word(setup) -> Optional[str]:
    """"🎾 Reversal Squeeze" — the setup's glyph + label from GC.SUBS; None for an unknown setup."""
    for key, glyph, label in GC.SUBS:
        if key == setup:
            return f"{glyph} {label}"
    return None


def _first_setup(entry) -> Optional[str]:
    ss = [s for s in (entry.get("setups") if isinstance(entry.get("setups"), list) else []) if s in GC.SETUPS]
    return min(ss, key=GC.SETUPS.index) if ss else None


def _kind_words(entry) -> list:
    kinds = entry.get("kinds") if isinstance(entry.get("kinds"), list) else []
    out = []
    for k in C.EOD_KINDS:
        if k not in kinds:
            continue
        if k == _INTACT:
            w = _setup_word(_first_setup(entry))
            if w is None:
                continue
            out.append(C.EOD_CHIP_KIND[k].format(setup=w))
        else:
            out.append(C.EOD_CHIP_KIND[k].format(top=C.EOD_TOP_PCT))
    return out


def _reason_text(entry) -> str:
    from . import runners as RN
    words = _kind_words(entry)
    pct = _num(entry.get("pct"))
    if pct is not None:
        return " · ".join([C.EOD_CHIP_LEAD.format(pct=RN.pct_show(pct))] + words)
    return " ".join([C.EOD_CHIP_NO_PCT] + ([" · ".join(words)] if words else []))


def _day_md(iso) -> tuple:
    d = _as_date(iso)
    return (d.strftime("%a"), d.strftime("%m-%d")) if d is not None else ("—", "—")


def _parts(entry) -> str:
    from chart_maps.gajjala import tab as GT
    from . import runners as RN
    kinds = entry.get("kinds") if isinstance(entry.get("kinds"), list) else []
    out = ""
    for k in C.EOD_KINDS:
        if k not in kinds:
            continue
        if k == _DEMAND:
            k10 = entry.get("k10") if isinstance(entry.get("k10"), dict) else {}
            pos = _num(k10.get("close_pos"))
            frac = max(0.0, (1.0 - pos) * 100.0) if pos is not None else GC.K10_CLOSE_TOP_FRAC * 100.0
            out += C.EOD_TITLE_DEMAND.format(pass_et=_str(k10.get("pass_et")) or "—", frac=frac,
                                             vol=GT._compact(_num(k10.get("ah_volume"))) or "—",
                                             ah=RN.pct_show(_num(k10.get("ah_gain_pct"))) or "—")
        elif k == _TOP:
            rank, n, kk = (_num(entry.get(x)) for x in ("rank", "n", "k"))
            out += C.EOD_TITLE_TOP.format(rank=int(rank) if rank is not None else "—",
                                          n=int(n) if n is not None else "—", top=C.EOD_TOP_PCT,
                                          k=int(kk) if kk is not None else "—")
        else:
            ws = [w for w in (_setup_word(s) for s in sorted(
                [s for s in (entry.get("setups") or []) if s in GC.SETUPS], key=GC.SETUPS.index)) if w]
            if ws:
                out += C.EOD_TITLE_INTACT.format(setup=", ".join(ws))
    return out


def _title(entry) -> str:
    from chart_maps.gajjala import tab as GT
    from . import runners as RN
    day, md = _day_md(entry.get("base_date"))
    seat_day, seat_md = _day_md(entry.get("session"))
    pct = _num(entry.get("pct"))
    if pct is None:
        return C.EOD_TITLE_NO_PCT.format(day=day, md=md, parts=_parts(entry), seat_day=seat_day, seat_md=seat_md,
                                         keep=C.EOD_KEEP_SESSIONS)
    return C.EOD_TITLE.format(day=day, md=md, close_et=_str(entry.get("close_et")) or "—",
                              close=GT._px(_num(entry.get("close"))), price=GT._px(_num(entry.get("price"))),
                              last_et=_str(entry.get("last_et")) or "—", pct=RN.pct_show(pct), parts=_parts(entry),
                              seat_day=seat_day, seat_md=seat_md, keep=C.EOD_KEEP_SESSIONS)


def _seated_et(entry) -> Optional[str]:
    return _str(entry.get("seated_et")) or _hhmm_et(entry.get("seated_at"))


def row_block(entry: dict, now, session) -> dict:
    """The 🤖 `auto` block of one 🌆 row — every word served, the FE composes none: the 🤖 tag, no sources, the
    reason chip (`reason_text`, the % FLOORED by `runners.pct_show`), its hover `title`, `added_text` "session i of
    keep", `why` C.EOD_WHY. Every number through `potential._num` — NaN is never served."""
    entry = entry if isinstance(entry, dict) else {}
    sym = _str(entry.get("symbol")) or ""
    at = _seated_et(entry)
    t = _et_of(entry.get("seated_at"))
    win = [d.isoformat() for d in keep_window(session)]        # oldest first: the board session is "session 1"
    es = entry.get("session")
    i = len(win) - win.index(es) if es in win else 1
    return {"tag": C.AUTO_TAG, "sources": [], "source_words": [], "text": C.EOD_ROW_TEXT.format(tag=C.AUTO_TAG),
            "reason_text": _reason_text(entry), "title": _title(entry), "volume_text": None, "volume_source": None,
            "added_et": at,
            "added_text": (C.EOD_ADDED_TEXT.format(md=t.strftime("%m-%d"), at=at, i=i, keep=C.EOD_KEEP_SESSIONS)
                           if t is not None and at else None),
            "leaving_text": None, "remove_title": C.EOD_REMOVE_TITLE.format(sym=sym), "why": C.EOD_WHY}


def when_block(entry, session) -> Optional[dict]:
    """The row's `org.when` — {bucket None, verb None, at_et (seated, ET), date (the ET date of seated_at), text (the
    reason chip), title}. None without an entry or a readable seat stamp."""
    if not isinstance(entry, dict) or not _str(entry.get("symbol")):
        return None
    t = _et_of(entry.get("seated_at"))
    if t is None:
        return None
    return {"bucket": None, "verb": None, "at_et": _seated_et(entry), "date": t.date().isoformat(),
            "text": _reason_text(entry), "title": _title(entry)}


def board_block(state, n) -> dict:
    """The board's `eod` head — {state, n, keep_sessions, text (C.EOD_UNREADABLE_TEXT only when unreadable)}."""
    st = state if state in C.EOD_STATES else _ST_UNREADABLE
    try:
        n = max(0, int(n))
    except (TypeError, ValueError):
        n = 0
    return {"state": st, "n": n if st == _ST_OK else 0, "keep_sessions": C.EOD_KEEP_SESSIONS,
            "text": C.EOD_UNREADABLE_TEXT if st == _ST_UNREADABLE else None}


def _or_words(ws: list) -> str:
    return ", ".join(ws[:-1]) + " or " + ws[-1] if len(ws) > 1 else "".join(ws)


def rules_line() -> str:
    """The ⓘ line — every number from the constants at CALL time; only the ON groups are listed. "" when off."""
    on = [k for k in C.EOD_KINDS if k in C.EOD_KINDS_ON]
    if not C.EOD_ON or not on:
        return ""
    setups = _or_words([w for w in (_setup_word(s) for s in C.EOD_INTACT_SETUPS) if w])
    groups = {
        _DEMAND: (f"EOD demand — your K10 🌙 at the last after-hours pass (close in the top "
                  f"{GC.K10_CLOSE_TOP_FRAC * 100:.0f}% of the day's range, after-hours volume "
                  f"{GC.K10_AH_MIN_VOLUME:,} or more, after-hours gain +{GC.K10_AH_MIN_GAIN_PCT:g}% or more)"),
        _TOP: (f"the top {C.EOD_TOP_PCT:g}% of that session's Gajjala scanner names by the last after-hours read vs "
               f"the regular close, still above it"),
        _INTACT: f"a {setups} potential still live at the end of the session"}
    body = "; ".join(f"({string.ascii_lowercase[i]}) {groups[k]}" for i, k in enumerate(on))
    types = "/".join(sorted(GC.SCAN_INSTRUMENT_TYPES or (), reverse=True)) or "every instrument type"
    return (f"{C.EOD_GLYPH} End of session → a {C.AUTO_TAG} seat for {C.EOD_KEEP_SESSIONS} sessions, judged once at the "
            f"first 👀 minute of the next session from Gajjala's stored reads of the last one: {body}. "
            f"${GC.SCAN_MIN_PRICE:.2f}–${GC.SCAN_MAX_PRICE:g} (under $2 too), {types} only; up to {C.EOD_MAX_SEATS} a "
            f"session, beside the {C.AUTO_TAG} {C.AUTO_MAX_SYMBOLS}; never rings. Caution — the 11-17 study "
            f"({C.EOD_CAUTION_N} of Gajjala's listed names whose after-hours high ran +{C.EOD_CAUTION_LINE_PCT:g}% or "
            f"more over the close, in-sample): next day they fell further from the open (median open→low "
            f"{C.EOD_CAUTION_OPEN_LOW:+.1f}% vs {C.EOD_CAUTION_OPEN_LOW_PLACEBO:+.1f}% for matched names) and "
            f"{C.EOD_CAUTION_RETAKE:.1f}% retook the after-hours high vs {C.EOD_CAUTION_RETAKE_PLACEBO:.1f}% — wait "
            f"for Gajjala's setup; never chase the open. UNMEASURED.")


__all__ = ["keep_window", "entries_in_window", "blocked", "post_read", "top_k", "top_names", "intact_names",
           "candidates", "select", "merge", "read_doc", "last_ah_pass", "judge", "step", "current_symbols", "dismiss",
           "read", "row_block", "when_block", "board_block", "rules_line"]
